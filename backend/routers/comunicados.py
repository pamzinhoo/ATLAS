from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from sqlalchemy.orm import Session
from typing import List, Optional
import aiofiles, os, uuid
from database import get_db
from models.models import Aluno, Comunicado, Notificacao, PerfilEnum, Responsavel, Usuario, Turma
from schemas.schemas import ComunicadoCreate, ComunicadoOut
from utils.security import get_current_user, require_perfil

router = APIRouter(tags=["Comunicados"])
UPLOAD_DIR = "uploads/comunicados"
os.makedirs(UPLOAD_DIR, exist_ok=True)

_ALLOWED_MIME = {"application/pdf", "image/png", "image/jpeg"}
_ALLOWED_EXT  = {"pdf", "png", "jpg", "jpeg"}
_MAX_SIZE     = 5 * 1024 * 1024  # 5 MB


@router.get("/", response_model=List[ComunicadoOut])
def list_comunicados(
    segmento: Optional[str] = None,
    turma_id: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    q = db.query(Comunicado)
    if current_user.escola_id is not None:
        q = q.filter(Comunicado.escola_id == current_user.escola_id)
    if current_user.perfil.value == "aluno":
        turma_id_aluno = current_user.aluno.turma_id if current_user.aluno else None
        q = q.filter(
            (Comunicado.segmento == "geral") |
            (Comunicado.segmento == "aluno") |
            ((Comunicado.segmento == "turma") & (Comunicado.turma_id == turma_id_aluno))
        )
    elif current_user.perfil.value == "responsavel":
        aid = current_user.responsavel.aluno_id if current_user.responsavel else None
        aluno = current_user.responsavel.aluno if current_user.responsavel else None
        turma_id_aluno = aluno.turma_id if aluno else None
        q = q.filter(
            (Comunicado.segmento == "geral") |
            (Comunicado.segmento == "responsavel") |
            ((Comunicado.segmento == "turma") & (Comunicado.turma_id == turma_id_aluno))
        )
    elif current_user.perfil.value == "professor":
        if segmento:
            q = q.filter(Comunicado.segmento == segmento)
    if turma_id:
        q = q.filter(Comunicado.turma_id == turma_id)
    return q.order_by(Comunicado.fixado.desc(), Comunicado.created_at.desc()).all()


@router.post("/", response_model=ComunicadoOut)
def create_comunicado(
    body: ComunicadoCreate,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("professor", "coordenador", "diretor", "admin")),
):
    comunicado = Comunicado(**body.model_dump(), autor_id=current_user.id, escola_id=current_user.escola_id)
    db.add(comunicado)
    db.flush()
    destinatarios = _destinatarios_comunicado(db, comunicado, current_user)
    for user in destinatarios:
        if user.id == current_user.id:
            continue
        db.add(Notificacao(
            usuario_id=user.id,
            titulo=f"Novo comunicado: {comunicado.titulo}",
            mensagem=comunicado.conteudo[:500],
            tipo="comunicado",
            link="avisos",
        ))
    db.commit()
    db.refresh(comunicado)
    return comunicado


def _destinatarios_comunicado(db: Session, comunicado: Comunicado, current_user: Usuario):
    q = db.query(Usuario).filter(Usuario.ativo == True)
    if current_user.escola_id is not None:
        q = q.filter(Usuario.escola_id == current_user.escola_id)

    if comunicado.segmento == "aluno":
        return q.filter(Usuario.perfil == PerfilEnum.aluno).all()
    if comunicado.segmento == "professor":
        return q.filter(Usuario.perfil == PerfilEnum.professor).all()
    if comunicado.segmento == "responsavel":
        return q.filter(Usuario.perfil == PerfilEnum.responsavel).all()
    if comunicado.segmento == "turma" and comunicado.turma_id:
        alunos = db.query(Aluno).filter(Aluno.turma_id == comunicado.turma_id).all()
        user_ids = {a.usuario_id for a in alunos}
        aluno_ids = [a.id for a in alunos]
        responsaveis = db.query(Responsavel).filter(Responsavel.aluno_id.in_(aluno_ids)).all() if aluno_ids else []
        user_ids.update(r.usuario_id for r in responsaveis)
        return q.filter(Usuario.id.in_(user_ids)).all() if user_ids else []
    return q.all()


@router.post("/{com_id}/upload")
async def upload_anexo(
    com_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("professor", "coordenador", "diretor", "admin")),
):
    com = db.query(Comunicado).filter(Comunicado.id == com_id).first()
    if not com:
        raise HTTPException(404, "Comunicado não encontrado")

    # V-07: valida extensão, MIME e tamanho
    ext = (file.filename.rsplit(".", 1)[-1].lower()) if "." in file.filename else ""
    if ext not in _ALLOWED_EXT:
        raise HTTPException(400, f"Extensão não permitida. Use: {', '.join(_ALLOWED_EXT)}")
    if file.content_type not in _ALLOWED_MIME:
        raise HTTPException(400, f"Tipo de arquivo não permitido: {file.content_type}")
    content = await file.read()
    if len(content) > _MAX_SIZE:
        raise HTTPException(400, "Arquivo muito grande. Limite: 5 MB")

    fname = f"{uuid.uuid4()}.{ext}"
    path = os.path.join(UPLOAD_DIR, fname)
    async with aiofiles.open(path, "wb") as f:
        await f.write(content)
    com.arquivo_url = f"/uploads/comunicados/{fname}"
    db.commit()
    return {"arquivo_url": com.arquivo_url}


@router.delete("/{com_id}")
def delete_comunicado(
    com_id: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("coordenador", "diretor", "admin")),
):
    com = db.query(Comunicado).filter(Comunicado.id == com_id).first()
    if not com:
        raise HTTPException(404, "Comunicado não encontrado")
    db.delete(com)
    db.commit()
    return {"message": "Comunicado removido"}


@router.get("/notificacoes")
def get_notificacoes(
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    notifs = db.query(Notificacao).filter(
        Notificacao.usuario_id == current_user.id
    ).order_by(Notificacao.created_at.desc()).limit(20).all()
    unread = sum(1 for n in notifs if not n.lida)
    return {
        "total": len(notifs),
        "nao_lidas": unread,
        "notificacoes": [
            {"id": n.id, "titulo": n.titulo, "mensagem": n.mensagem,
             "tipo": n.tipo, "lida": n.lida, "created_at": n.created_at}
            for n in notifs
        ]
    }


@router.put("/notificacoes/{notif_id}/lida")
def mark_read(
    notif_id: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    notif = db.query(Notificacao).filter(
        Notificacao.id == notif_id,
        Notificacao.usuario_id == current_user.id
    ).first()
    if notif:
        notif.lida = True
        db.commit()
    return {"message": "Marcada como lida"}
