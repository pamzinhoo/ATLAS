from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from sqlalchemy.orm import Session
from typing import Optional
import os, uuid
from database import get_db
from models.models import Aluno, Disciplina, MuralPost, Responsavel, Turma, Usuario
from services import realtime, storage
from utils.security import block_support_mode, get_current_user, normalizar_escola_id_usuario, require_perfil

router = APIRouter(tags=["Mural"])

UPLOAD_DIR = "uploads/mural"
os.makedirs(UPLOAD_DIR, exist_ok=True)

_ALLOWED_EXT = {"pdf", "png", "jpg", "jpeg", "webp"}
_ALLOWED_MIME = {"application/pdf", "image/png", "image/jpeg", "image/webp"}
_MAX_SIZE = 8 * 1024 * 1024


def _school_id(current_user: Usuario):
    escola_id = normalizar_escola_id_usuario(current_user)
    if not escola_id:
        raise HTTPException(403, "Usuario sem escola vinculada")
    return escola_id


def _recipient_usuario_ids(db: Session, escola_id: int, turma_id: Optional[int]) -> list[int]:
    """Usuario_id dos alunos (e respectivos responsaveis) que devem ver o post:
    da turma informada, ou da escola inteira quando o post nao e de uma turma especifica."""
    alunos_q = db.query(Aluno).join(Usuario, Aluno.usuario_id == Usuario.id).filter(Usuario.escola_id == escola_id)
    if turma_id:
        alunos_q = alunos_q.filter(Aluno.turma_id == turma_id)
    alunos = alunos_q.all()
    aluno_ids = [a.id for a in alunos]
    usuario_ids = [a.usuario_id for a in alunos]
    if aluno_ids:
        resp_ids = [
            row[0] for row in db.query(Responsavel.usuario_id).filter(Responsavel.aluno_id.in_(aluno_ids)).all()
        ]
        usuario_ids.extend(resp_ids)
    return usuario_ids


def _ensure_turma_access(db: Session, turma_id: Optional[int], current_user: Usuario):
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


def _ensure_post_manage_access(db: Session, post: MuralPost, current_user: Usuario):
    if not current_user.escola_id or post.escola_id != current_user.escola_id:
        raise HTTPException(403, "Acesso negado")
    if current_user.perfil.value == "professor" and post.autor_id != current_user.id:
        raise HTTPException(403, "Professor so pode gerenciar seus proprios posts")


async def _validate_upload(arquivo: UploadFile) -> bytes:
    ext = (arquivo.filename.rsplit(".", 1)[-1].lower()) if arquivo and arquivo.filename and "." in arquivo.filename else ""
    if ext not in _ALLOWED_EXT:
        raise HTTPException(400, f"Extensao nao permitida. Use: {', '.join(sorted(_ALLOWED_EXT))}")
    if (arquivo.content_type or "").lower() not in _ALLOWED_MIME:
        raise HTTPException(400, f"Tipo de arquivo nao permitido: {arquivo.content_type}")
    content = await arquivo.read()
    if len(content) > _MAX_SIZE:
        raise HTTPException(400, "Arquivo muito grande. Limite: 8 MB")
    if ext == "pdf" and not content.startswith(b"%PDF"):
        raise HTTPException(400, "PDF invalido")
    if ext in {"jpg", "jpeg"} and not content.startswith(b"\xff\xd8\xff"):
        raise HTTPException(400, "Imagem JPEG invalida")
    if ext == "png" and not content.startswith(b"\x89PNG\r\n\x1a\n"):
        raise HTTPException(400, "Imagem PNG invalida")
    if ext == "webp" and not (content.startswith(b"RIFF") and content[8:12] == b"WEBP"):
        raise HTTPException(400, "Imagem WEBP invalida")
    return content


@router.get("/")
def list_posts(
    turma_id: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    q = db.query(MuralPost)
    if current_user.perfil.value == "admin":
        raise HTTPException(403, "Acesso negado para este perfil")
    escola_id = _school_id(current_user)
    q = q.filter(MuralPost.escola_id == escola_id)
    if current_user.perfil.value == "aluno":
        if not current_user.aluno or not current_user.aluno.turma_id:
            raise HTTPException(403, "Aluno sem turma vinculada")
        turma_id = current_user.aluno.turma_id
    elif current_user.perfil.value == "responsavel":
        if not current_user.responsavel or not current_user.responsavel.aluno or not current_user.responsavel.aluno.turma_id:
            raise HTTPException(403, "Responsavel sem aluno/turma vinculada")
        turma_id = current_user.responsavel.aluno.turma_id
    if turma_id:
        q = q.filter((MuralPost.turma_id == turma_id) | (MuralPost.turma_id == None))
    posts = q.order_by(MuralPost.fixado.desc(), MuralPost.created_at.desc()).limit(50).all()
    return [{
        "id": p.id, "titulo": p.titulo, "conteudo": p.conteudo,
        "tipo": p.tipo, "arquivo_url": p.arquivo_url, "fixado": p.fixado,
        "turma_id": p.turma_id,
        "autor_id": p.autor_id,
        "created_at": str(p.created_at),
    } for p in posts]


@router.post("/")
async def create_post(
    titulo: str = Form(...),
    conteudo: str = Form(...),
    tipo: str = Form("recado"),
    turma_id: int = Form(None),
    fixado: bool = Form(False),
    arquivo: UploadFile = File(None),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("professor", "coordenador", "diretor")),
    _: Usuario = Depends(block_support_mode),
):
    _ensure_turma_access(db, turma_id, current_user)
    arquivo_url = None
    if arquivo and arquivo.filename:
        content = await _validate_upload(arquivo)
        ext = arquivo.filename.rsplit(".", 1)[-1].lower()
        fname = f"{uuid.uuid4()}.{ext}"
        storage.save_bytes("mural", fname, content)
        arquivo_url = f"/uploads/mural/{fname}"

    post = MuralPost(
        escola_id=current_user.escola_id,
        turma_id=turma_id, autor_id=current_user.id,
        titulo=titulo, conteudo=conteudo, tipo=tipo,
        arquivo_url=arquivo_url, fixado=fixado,
    )
    db.add(post)
    db.commit()
    db.refresh(post)

    for usuario_id in _recipient_usuario_ids(db, current_user.escola_id, turma_id):
        realtime.push_to_user(usuario_id, {"type": "conteudo_novo", "rota": "mural"})

    return {"id": post.id, "titulo": post.titulo}


@router.put("/{post_id}/fixar")
def toggle_fixado(
    post_id: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("professor", "coordenador", "diretor")),
    _: Usuario = Depends(block_support_mode),
):
    post = db.query(MuralPost).filter(MuralPost.id == post_id).first()
    if not post:
        raise HTTPException(404, "Post não encontrado")
    _ensure_post_manage_access(db, post, current_user)
    post.fixado = not post.fixado
    db.commit()
    return {"fixado": post.fixado}


@router.delete("/{post_id}")
def delete_post(
    post_id: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("professor", "coordenador", "diretor")),
    _: Usuario = Depends(block_support_mode),
):
    post = db.query(MuralPost).filter(MuralPost.id == post_id).first()
    if not post:
        raise HTTPException(404, "Post não encontrado")
    _ensure_post_manage_access(db, post, current_user)
    turma_id = post.turma_id
    escola_id = post.escola_id
    db.delete(post)
    db.commit()
    for usuario_id in _recipient_usuario_ids(db, escola_id, turma_id):
        realtime.push_to_user(usuario_id, {"type": "conteudo_removido", "rota": "mural"})
    return {"ok": True}
