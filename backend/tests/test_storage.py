"""Testa a camada de storage (services/storage.py): modo disco local (padrao,
sem nenhuma env var nova) e modo S3-compativel (ativado via S3_BUCKET), usando
um cliente S3 falso em memoria para nao depender de rede/credenciais reais.
"""
import importlib

import pytest

from config import settings
import services.storage as storage


@pytest.fixture(autouse=True)
def _reset_storage_state():
    yield
    settings.S3_BUCKET = ""
    storage._s3_client = None


def test_disco_local_round_trip(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    importlib.reload(storage)
    assert storage.using_s3() is False

    storage.save_bytes("fotos", "a.png", b"conteudo-fake")
    assert storage.exists("fotos", "a.png") is True
    assert storage.read_bytes("fotos", "a.png") == b"conteudo-fake"

    storage.delete("fotos", "a.png")
    assert storage.exists("fotos", "a.png") is False
    assert storage.read_bytes("fotos", "a.png") is None


class _FakeS3Client:
    class exceptions:
        class NoSuchKey(Exception):
            pass

    def __init__(self):
        self._objects = {}

    def put_object(self, Bucket, Key, Body):
        self._objects[(Bucket, Key)] = Body

    def get_object(self, Bucket, Key):
        if (Bucket, Key) not in self._objects:
            raise self.exceptions.NoSuchKey()
        return {"Body": _FakeBody(self._objects[(Bucket, Key)])}

    def head_object(self, Bucket, Key):
        if (Bucket, Key) not in self._objects:
            raise Exception("not found")
        return {}

    def delete_object(self, Bucket, Key):
        self._objects.pop((Bucket, Key), None)


class _FakeBody:
    def __init__(self, data: bytes):
        self._data = data

    def read(self):
        return self._data


def test_s3_round_trip_usa_cliente_configurado(monkeypatch):
    settings.S3_BUCKET = "meu-bucket-teste"
    fake_client = _FakeS3Client()
    monkeypatch.setattr(storage, "_get_s3_client", lambda: fake_client)

    assert storage.using_s3() is True
    storage.save_bytes("documentos", "doc1.pdf", b"%PDF-fake")
    assert storage.exists("documentos", "doc1.pdf") is True
    assert storage.read_bytes("documentos", "doc1.pdf") == b"%PDF-fake"

    storage.delete("documentos", "doc1.pdf")
    assert storage.exists("documentos", "doc1.pdf") is False
    assert storage.read_bytes("documentos", "doc1.pdf") is None
