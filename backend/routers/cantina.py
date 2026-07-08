from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List, Optional

from database import get_db
from models.models import CantinaProduto, Usuario
from schemas.schemas import CantinaProdutoCreate, CantinaProdutoOut
from utils.security import block_support_mode, get_current_user, normalizar_escola_id_usuario, require_perfil

router = APIRouter(tags=["Cantina"])


def _eid(current_user: Usuario) -> int:
    if current_user.perfil.value == "admin":
        raise HTTPException(403, "Acesso negado para este perfil")
    escola_id = normalizar_escola_id_usuario(current_user)
    if not escola_id:
        raise HTTPException(403, "Usuario sem escola vinculada")
    return escola_id


@router.get("/produtos", response_model=List[CantinaProdutoOut])
def list_produtos(
    apenas_disponiveis: bool = False,
    categoria: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    eid = _eid(current_user)
    q = db.query(CantinaProduto).filter(CantinaProduto.escola_id == eid, CantinaProduto.ativo == True)
    if apenas_disponiveis:
        q = q.filter(CantinaProduto.quantidade_disponivel > 0)
    if categoria:
        q = q.filter(CantinaProduto.categoria == categoria)
    return q.order_by(CantinaProduto.categoria, CantinaProduto.nome).all()


@router.post("/produtos", response_model=CantinaProdutoOut)
def create_produto(
    body: CantinaProdutoCreate,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("coordenador", "diretor")),
    _: Usuario = Depends(block_support_mode),
):
    eid = _eid(current_user)
    produto = CantinaProduto(
        **body.model_dump(),
        escola_id=eid,
        criado_por=current_user.id,
    )
    db.add(produto)
    db.commit()
    db.refresh(produto)
    return produto


@router.put("/produtos/{produto_id}", response_model=CantinaProdutoOut)
def update_produto(
    produto_id: int,
    body: CantinaProdutoCreate,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("coordenador", "diretor")),
    _: Usuario = Depends(block_support_mode),
):
    eid = _eid(current_user)
    produto = db.query(CantinaProduto).filter(
        CantinaProduto.id == produto_id, CantinaProduto.escola_id == eid
    ).first()
    if not produto:
        raise HTTPException(404, "Produto nao encontrado")
    for k, v in body.model_dump().items():
        setattr(produto, k, v)
    db.commit()
    db.refresh(produto)
    return produto


@router.delete("/produtos/{produto_id}")
def delete_produto(
    produto_id: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("coordenador", "diretor")),
    _: Usuario = Depends(block_support_mode),
):
    eid = _eid(current_user)
    produto = db.query(CantinaProduto).filter(
        CantinaProduto.id == produto_id, CantinaProduto.escola_id == eid
    ).first()
    if not produto:
        raise HTTPException(404, "Produto nao encontrado")
    produto.ativo = False
    db.commit()
    return {"message": "Produto removido"}
