from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from sqlalchemy.orm import Session
from typing import Optional
import aiofiles, os, uuid
from database import get_db
from models.models import MuralPost, Usuario
from utils.security import block_support_mode, get_current_user, require_perfil

router = APIRouter(tags=["Mural"])

UPLOAD_DIR = "uploads/mural"
os.makedirs(UPLOAD_DIR, exist_ok=True)


@router.get("/")
def list_posts(
    turma_id: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    q = db.query(MuralPost)
    if current_user.escola_id:
        q = q.filter(MuralPost.escola_id == current_user.escola_id)
    if current_user.perfil.value == "aluno" and current_user.aluno:
        turma_id = current_user.aluno.turma_id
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
    current_user: Usuario = Depends(require_perfil("professor", "coordenador", "diretor", "admin")),
    _: Usuario = Depends(block_support_mode),
):
    arquivo_url = None
    if arquivo and arquivo.filename:
        ext = os.path.splitext(arquivo.filename)[1]
        fname = f"{uuid.uuid4()}{ext}"
        path = os.path.join(UPLOAD_DIR, fname)
        async with aiofiles.open(path, "wb") as f:
            await f.write(await arquivo.read())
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
    return {"id": post.id, "titulo": post.titulo}


@router.put("/{post_id}/fixar")
def toggle_fixado(
    post_id: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("professor", "coordenador", "diretor", "admin")),
    _: Usuario = Depends(block_support_mode),
):
    post = db.query(MuralPost).filter(MuralPost.id == post_id).first()
    if not post:
        raise HTTPException(404, "Post não encontrado")
    post.fixado = not post.fixado
    db.commit()
    return {"fixado": post.fixado}


@router.delete("/{post_id}")
def delete_post(
    post_id: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("professor", "coordenador", "diretor", "admin")),
    _: Usuario = Depends(block_support_mode),
):
    post = db.query(MuralPost).filter(MuralPost.id == post_id).first()
    if not post:
        raise HTTPException(404, "Post não encontrado")
    db.delete(post)
    db.commit()
    return {"ok": True}
