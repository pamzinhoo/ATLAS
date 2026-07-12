from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from sqlalchemy.orm import Session
from typing import List, Optional
import os, uuid
from database import get_db
from models.models import Aluno, Comunicado, Disciplina, Notificacao, PerfilEnum, Professor, Responsavel, Usuario, Turma
from schemas.schemas import ComunicadoCreate, ComunicadoOut
from services import storage
from services.notificacoes import criar_notificacao
from utils.security import block_support_mode, get_current_user, normalizar_escola_id_usuario, require_perfil

router = APIRouter(tags=["Comunicados"])
UPLOAD_DIR = "uploads/comunicados"
os.makedirs(UPLOAD_DIR, exist_ok=True)

_ALLOWED_MIME = {"application/pdf", "image/png", "image/jpeg"}
_ALLOWED_EXT  = {"pdf", "png", "jpg", "jpeg"}
_MAX_SIZE     = 5 * 1024 * 1024  # 5 MB


def _ensure_comunicado_school_access(com: Comunicado, current_user: Usuario, *, allow_author: bool = False):
    if not current_user.escola_id or com.escola_id != current_user.escola_id:
        raise HTTPException(403, "Acesso negado")
    if allow_author and current_user.perfil.value == "professor" and com.autor_id != current_user.id:
        raise HTTPException(403, "Acesso negado")


def _ensure_turma_school(db: Session, turma_id: Optional[int], current_user: Usuario):
    if not turma_id:
        return
    turma = db.query(Turma).filter(Turma.id == turma_id).first()
    if not turma:
        raise HTTPException(404, "Turma nao encontrada")
    if turma.escola_id != current_user.escola_id:
        raise HTTPException(403, "Turma de outra escola")
    if current_user.perfil.value == "professor":
        if not current_user.professor:
            raise HTTPException(403, "Professor sem vinculo")
        vinculo = db.query(Disciplina).filter(
            Disciplina.turma_id == turma_id,
            Disciplina.professor_id == current_user.professor.id,
            Disciplina.ativo == True,
        ).first()
        if not vinculo:
            raise HTTPException(403, "Professor nao vinculado a esta turma")


@router.get("/", response_model=List[ComunicadoOut])
def list_comunicados(
    segmento: Optional[str] = None,
    turma_id: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    q = db.query(Comunicado)
    escola_id = normalizar_escola_id_usuario(current_user)
    if current_user.perfil.value == "admin":
        raise HTTPException(403, "Acesso negado para este perfil")
    if escola_id is None:
        raise HTTPException(403, "Usuario sem escola vinculada")
    q = q.filter(Comunicado.escola_id == escola_id)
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
    current_user: Usuario = Depends(require_perfil("professor", "coordenador", "diretor")),
    _: Usuario = Depends(block_support_mode),
):
    _ensure_turma_school(db, body.turma_id, current_user)
    escola_id = normalizar_escola_id_usuario(current_user)
    if escola_id is None:
        raise HTTPException(403, "Usuario sem escola vinculada")
    comunicado = Comunicado(**body.model_dump(), autor_id=current_user.id, escola_id=escola_id)
    db.add(comunicado)
    db.flush()

    usuarios = db.query(Usuario).filter(Usuario.escola_id == escola_id, Usuario.id != current_user.id)
    segmento = (body.segmento or "geral").lower()
    destinatarios = []

    if segmento == "geral":
        destinatarios = usuarios.all()
    elif segmento == "turma" and body.turma_id:
        aluno_ids = db.query(Aluno.usuario_id).filter(Aluno.turma_id == body.turma_id).all()
        responsavel_ids = (
            db.query(Responsavel.usuario_id)
            .join(Aluno, Responsavel.aluno_id == Aluno.id)
            .filter(Aluno.turma_id == body.turma_id)
            .all()
        )
        professor_ids = (
            db.query(Usuario.id)
            .join(Professor, Professor.usuario_id == Usuario.id)
            .join(Disciplina, Disciplina.professor_id == Professor.id)
            .filter(Disciplina.turma_id == body.turma_id, Usuario.escola_id == escola_id)
            .distinct()
            .all()
        )
        allowed_ids = {row[0] for row in aluno_ids + responsavel_ids + professor_ids if row and row[0]}
        destinatarios = usuarios.filter(Usuario.id.in_(allowed_ids)).all() if allowed_ids else []
    else:
        perfil_map = {
            "aluno": PerfilEnum.aluno,
            "responsavel": PerfilEnum.responsavel,
            "professor": PerfilEnum.professor,
            "coordenador": PerfilEnum.coordenador,
            "diretor": PerfilEnum.diretor,
        }
        perfil_destino = perfil_map.get(segmento)
        destinatarios = usuarios.filter(Usuario.perfil == perfil_destino).all() if perfil_destino else []

    for usuario in destinatarios:
        criar_notificacao(
            db,
            usuario_id=usuario.id,
            titulo=comunicado.titulo,
            mensagem=comunicado.conteudo,
            tipo="comunicado",
            link="#caixa-entrada",
            comunicado_id=comunicado.id,
        )
    db.commit()
    db.refresh(comunicado)
    return comunicado


@router.post("/{com_id}/upload")
async def upload_anexo(
    com_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("professor", "coordenador", "diretor")),
    _: Usuario = Depends(block_support_mode),
):
    com = db.query(Comunicado).filter(Comunicado.id == com_id).first()
    if not com:
        raise HTTPException(404, "Comunicado não encontrado")
    _ensure_comunicado_school_access(com, current_user, allow_author=True)

    # V-07: valida extensão, MIME e tamanho
    ext = (file.filename.rsplit(".", 1)[-1].lower()) if "." in file.filename else ""
    if ext not in _ALLOWED_EXT:
        raise HTTPException(400, f"Extensão não permitida. Use: {', '.join(_ALLOWED_EXT)}")
    if file.content_type not in _ALLOWED_MIME:
        raise HTTPException(400, f"Tipo de arquivo não permitido: {file.content_type}")
    content = await file.read()
    if len(content) > _MAX_SIZE:
        raise HTTPException(400, "Arquivo muito grande. Limite: 5 MB")
    if ext == "pdf" and not content.startswith(b"%PDF"):
        raise HTTPException(400, "PDF invalido")
    if ext in {"jpg", "jpeg"} and not content.startswith(b"\xff\xd8\xff"):
        raise HTTPException(400, "Imagem JPEG invalida")
    if ext == "png" and not content.startswith(b"\x89PNG\r\n\x1a\n"):
        raise HTTPException(400, "Imagem PNG invalida")

    fname = f"{uuid.uuid4()}.{ext}"
    storage.save_bytes("comunicados", fname, content)
    com.arquivo_url = f"/uploads/comunicados/{fname}"
    db.commit()
    return {"arquivo_url": com.arquivo_url}


@router.delete("/notificacoes/{notif_id}")
def delete_notificacao(
    notif_id: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
    _: Usuario = Depends(block_support_mode),
):
    # Oculta em vez de apagar de verdade: notificacoes de comunicado sao
    # recriadas pelo backfill (_backfill_comunicado_notificacoes) se o
    # registro sumir de vez, entao um "apagar" real ressuscitaria o item.
    notif = db.query(Notificacao).filter(
        Notificacao.id == notif_id,
        Notificacao.usuario_id == current_user.id,
    ).first()
    if notif:
        notif.oculta = True
        db.commit()
    return {"message": "Notificacao removida"}


@router.delete("/notificacoes")
def delete_all_notificacoes(
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
    _: Usuario = Depends(block_support_mode),
):
    db.query(Notificacao).filter(
        Notificacao.usuario_id == current_user.id,
        Notificacao.oculta == False,
    ).update({"oculta": True}, synchronize_session=False)
    db.commit()
    return {"message": "Historico da caixa de entrada limpo"}


# IMPORTANTE: esta rota tem que vir DEPOIS de /notificacoes e /notificacoes/{notif_id}
# acima. "/{com_id}" e um segmento generico e o Starlette casa rotas na ordem
# de registro - se viesse antes, "/comunicados/notificacoes" seria capturado
# aqui (tentando converter "notificacoes" pra int) em vez de cair na rota certa.
@router.delete("/{com_id}")
def delete_comunicado(
    com_id: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("coordenador", "diretor")),
    _: Usuario = Depends(block_support_mode),
):
    com = db.query(Comunicado).filter(Comunicado.id == com_id).first()
    if not com:
        raise HTTPException(404, "Comunicado não encontrado")
    _ensure_comunicado_school_access(com, current_user)
    # Remove primeiro as notificacoes vinculadas para nao violar a FK
    # notificacoes.comunicado_id -> comunicados.id (sem cascade no banco).
    db.query(Notificacao).filter(Notificacao.comunicado_id == com.id).delete(synchronize_session=False)
    db.delete(com)
    db.commit()
    return {"message": "Comunicado removido"}


def _backfill_comunicado_notificacoes(db: Session, current_user: Usuario):
    """Garante que comunicados ja existentes (publicados antes do usuario logar/existir)
    gerem notificacao para ele, em vez de depender apenas do disparo no momento da criacao."""
    if not current_user.escola_id:
        return
    q = db.query(Comunicado).filter(
        Comunicado.escola_id == current_user.escola_id,
        Comunicado.autor_id != current_user.id,
    )
    perfil = current_user.perfil.value
    if perfil == "aluno":
        turma_id_aluno = current_user.aluno.turma_id if current_user.aluno else None
        q = q.filter(
            (Comunicado.segmento == "geral") |
            (Comunicado.segmento == "aluno") |
            ((Comunicado.segmento == "turma") & (Comunicado.turma_id == turma_id_aluno))
        )
    elif perfil == "responsavel":
        aluno = current_user.responsavel.aluno if current_user.responsavel else None
        turma_id_aluno = aluno.turma_id if aluno else None
        q = q.filter(
            (Comunicado.segmento == "geral") |
            (Comunicado.segmento == "responsavel") |
            ((Comunicado.segmento == "turma") & (Comunicado.turma_id == turma_id_aluno))
        )

    comunicados = q.all()
    if not comunicados:
        return
    com_ids = [c.id for c in comunicados]
    ja_notificado = {
        row[0] for row in db.query(Notificacao.comunicado_id).filter(
            Notificacao.usuario_id == current_user.id,
            Notificacao.comunicado_id.in_(com_ids),
        ).all()
    }
    pendentes = [c for c in comunicados if c.id not in ja_notificado]
    if not pendentes:
        return
    for c in pendentes:
        criar_notificacao(
            db,
            usuario_id=current_user.id,
            titulo=c.titulo,
            mensagem=c.conteudo,
            tipo="comunicado_global" if c.segmento == "geral" else "comunicado",
            link="#comunicados",
            comunicado_id=c.id,
        )
    db.commit()


@router.get("/notificacoes")
def get_notificacoes(
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    _backfill_comunicado_notificacoes(db, current_user)
    notifs = db.query(Notificacao).filter(
        Notificacao.usuario_id == current_user.id,
        Notificacao.oculta == False,
    ).order_by(Notificacao.created_at.desc()).limit(20).all()
    unread = sum(1 for n in notifs if not n.lida)
    return {
        "total": len(notifs),
        "nao_lidas": unread,
        "notificacoes": [
            {"id": n.id, "titulo": n.titulo, "mensagem": n.mensagem,
             "tipo": n.tipo, "lida": n.lida, "link": n.link, "created_at": n.created_at}
            for n in notifs
        ]
    }


@router.put("/notificacoes/{notif_id}/lida")
def mark_read(
    notif_id: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
    _: Usuario = Depends(block_support_mode),
):
    notif = db.query(Notificacao).filter(
        Notificacao.id == notif_id,
        Notificacao.usuario_id == current_user.id
    ).first()
    if notif:
        notif.lida = True
        db.commit()
    return {"message": "Marcada como lida"}


@router.put("/notificacoes/lidas")
def mark_all_read(
    tipo: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
    _: Usuario = Depends(block_support_mode),
):
    q = db.query(Notificacao).filter(Notificacao.usuario_id == current_user.id, Notificacao.lida == False)
    if tipo:
        q = q.filter(Notificacao.tipo == tipo)
    for notif in q.all():
        notif.lida = True
    db.commit()
    return {"message": "Notificacoes marcadas como lidas"}
