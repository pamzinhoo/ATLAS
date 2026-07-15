"""Constantes e validacao de upload reutilizaveis entre routers.

Hoje usado apenas por `routers/atividades.py`, mas mantido em modulo separado
(em vez de local no router) para que outras features de upload (ex.: uma
futura revisao de `mural.py`/`tarefas.py`) possam reaproveitar as mesmas
checagens de assinatura de arquivo (magic bytes) sem duplicar codigo.
"""
import io
import logging

from fastapi import HTTPException, UploadFile

from config import settings

logger = logging.getLogger("atlas.uploads")

# Extensoes e mimetypes aceitos para anexos de atividades. Cobre os formatos
# mais comuns de entrega de aluno: imagem (foto de caderno), PDF, audio e video.
ATIVIDADE_ALLOWED_EXT = {"png", "jpg", "jpeg", "pdf", "mp3", "mp4"}
ATIVIDADE_ALLOWED_MIME = {
    "image/png",
    "image/jpeg",
    "application/pdf",
    "audio/mpeg",
    "video/mp4",
}

# 20 MB por arquivo: alunos podem anexar audio/video, que sao maiores que os
# PDFs/imagens do restante do sistema (mural.py usa 8MB, tarefas.py usa 10MB).
MAX_FILE_SIZE = 20 * 1024 * 1024
# Limite de anexos por entrega, para nao permitir upload ilimitado por aluno/atividade.
MAX_FILES_PER_ENTREGA = 5


def _looks_like_mp3(content: bytes) -> bool:
    if content.startswith(b"ID3"):
        return True
    # Frame sync de MPEG audio layer 3 (com ou sem CRC de protecao).
    return content[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2")


def _looks_like_mp4(content: bytes) -> bool:
    # Caixa "ftyp" comeca no byte 4 dos containers ISO BMFF (mp4/mov/m4a).
    return len(content) >= 8 and content[4:8] == b"ftyp"


def validar_assinatura_arquivo(ext: str, content: bytes) -> bool:
    """Confere se os magic bytes do conteudo batem com a extensao declarada."""
    if ext == "png":
        return content.startswith(b"\x89PNG\r\n\x1a\n")
    if ext in {"jpg", "jpeg"}:
        return content.startswith(b"\xff\xd8\xff")
    if ext == "pdf":
        return content.startswith(b"%PDF")
    if ext == "mp3":
        return _looks_like_mp3(content)
    if ext == "mp4":
        return _looks_like_mp4(content)
    return False


def escanear_antivirus(content: bytes) -> None:
    """Manda o conteudo para um daemon ClamAV (clamd) via rede antes de aceitar
    o upload. Levanta HTTPException se uma ameaca for encontrada.

    Se CLAMAV_ENABLED=False, e um no-op (comportamento historico). Se estiver
    habilitado mas o clamd nao responder: em producao falha fechado (rejeita o
    upload, para nao aceitar arquivo nao escaneado); em dev local so avisa no
    log e deixa passar, para nao travar quem nao tem clamd instalado na maquina.
    """
    if not settings.CLAMAV_ENABLED:
        return
    try:
        import clamd
        cd = clamd.ClamdNetworkSocket(host=settings.CLAMAV_HOST, port=settings.CLAMAV_PORT, timeout=10)
        resultado = cd.instream(io.BytesIO(content))
    except HTTPException:
        raise
    except Exception:
        if settings.deployed_runtime():
            logger.error("clamav.indisponivel host=%s port=%s", settings.CLAMAV_HOST, settings.CLAMAV_PORT)
            raise HTTPException(status_code=503, detail="Verificacao antivirus indisponivel. Tente novamente em instantes.")
        logger.warning("clamav.indisponivel (dev, upload liberado sem scan)")
        return
    status, assinatura = resultado.get("stream", (None, None))
    if status == "FOUND":
        logger.warning("clamav.ameaca_detectada assinatura=%s", assinatura)
        raise HTTPException(status_code=400, detail=f"Arquivo rejeitado: ameaca detectada ({assinatura}).")


async def validar_upload_atividade(arquivo: UploadFile) -> bytes:
    """Valida extensao, MIME declarado, tamanho e assinatura real do arquivo.

    Levanta HTTPException(400) para qualquer inconsistencia. Nunca confie
    apenas na extensao ou no content-type informado pelo cliente.
    """
    filename = arquivo.filename or ""
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ATIVIDADE_ALLOWED_EXT:
        raise HTTPException(400, f"Extensao nao permitida. Use: {', '.join(sorted(ATIVIDADE_ALLOWED_EXT))}")
    if (arquivo.content_type or "").lower() not in ATIVIDADE_ALLOWED_MIME:
        raise HTTPException(400, f"Tipo de arquivo nao permitido: {arquivo.content_type}")
    content = await arquivo.read()
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(400, "Arquivo muito grande. Limite: 20 MB")
    if not validar_assinatura_arquivo(ext, content):
        raise HTTPException(400, f"Conteudo do arquivo nao corresponde a extensao .{ext}")
    escanear_antivirus(content)
    return content
