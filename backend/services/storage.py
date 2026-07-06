"""Camada de storage para uploads (fotos, documentos, tarefas, mural, etc).

Por padrao grava/le em disco local, em "uploads/<subdir>/<filename>" (mesmo
layout usado historicamente pelo projeto). Quando `S3_BUCKET` esta configurado
(ver config.py), passa a gravar/ler em um bucket S3-compativel (Supabase
Storage, Cloudflare R2, AWS S3, etc.) em vez do disco local do processo -
necessario em hospedagens com disco efemero (ex.: Render free tier), onde
qualquer arquivo local e perdido a cada redeploy/restart.

Todas as funcoes recebem `subdir` (ex.: "fotos", "documentos") e `filename`
(sempre um nome gerado pelo backend, nunca o nome original enviado pelo
usuario - a geracao do nome continua responsabilidade de cada router).
"""
import os
from typing import Optional

from config import settings

UPLOADS_ROOT = "uploads"


def _local_path(subdir: str, filename: str) -> str:
    return os.path.join(UPLOADS_ROOT, subdir, filename)


def using_s3() -> bool:
    return bool(settings.S3_BUCKET)


_s3_client = None


def _get_s3_client():
    global _s3_client
    if _s3_client is None:
        import boto3

        _s3_client = boto3.client(
            "s3",
            endpoint_url=settings.S3_ENDPOINT_URL or None,
            region_name=settings.S3_REGION or None,
            aws_access_key_id=settings.S3_ACCESS_KEY_ID or None,
            aws_secret_access_key=settings.S3_SECRET_ACCESS_KEY or None,
        )
    return _s3_client


def _s3_key(subdir: str, filename: str) -> str:
    return f"{subdir}/{filename}"


def save_bytes(subdir: str, filename: str, content: bytes) -> None:
    """Grava o conteudo (usado tanto pelo caminho async quanto sync dos
    routers, ja que o proprio write em si e uma operacao rapida em memoria)."""
    if using_s3():
        _get_s3_client().put_object(
            Bucket=settings.S3_BUCKET,
            Key=_s3_key(subdir, filename),
            Body=content,
        )
        return
    path = _local_path(subdir, filename)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(content)


def read_bytes(subdir: str, filename: str) -> Optional[bytes]:
    if using_s3():
        try:
            obj = _get_s3_client().get_object(Bucket=settings.S3_BUCKET, Key=_s3_key(subdir, filename))
            return obj["Body"].read()
        except _get_s3_client().exceptions.NoSuchKey:
            return None
        except Exception:
            return None
    path = _local_path(subdir, filename)
    if not os.path.isfile(path):
        return None
    with open(path, "rb") as f:
        return f.read()


def exists(subdir: str, filename: str) -> bool:
    if using_s3():
        try:
            _get_s3_client().head_object(Bucket=settings.S3_BUCKET, Key=_s3_key(subdir, filename))
            return True
        except Exception:
            return False
    return os.path.isfile(_local_path(subdir, filename))


def delete(subdir: str, filename: str) -> None:
    if using_s3():
        try:
            _get_s3_client().delete_object(Bucket=settings.S3_BUCKET, Key=_s3_key(subdir, filename))
        except Exception:
            pass
        return
    path = _local_path(subdir, filename)
    if os.path.isfile(path):
        os.remove(path)
