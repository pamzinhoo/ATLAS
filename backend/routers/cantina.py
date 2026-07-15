from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session
from typing import List, Optional

from database import get_db
from models.models import CantinaConfig, CantinaPedido, CantinaProduto, Usuario
from schemas.schemas import CantinaProdutoCreate, CantinaProdutoOut
from utils.security import (
    block_support_mode,
    can_access_coord_features,
    get_current_user,
    normalizar_escola_id_usuario,
    require_perfil,
)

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


# ── Pix manual da cantina ───────────────────────────────────────────────────

class CantinaPixKeyOut(BaseModel):
    pix_key: Optional[str] = None
    pix_key_type: Optional[str] = None

    class Config:
        from_attributes = True


@router.get("/pix-key", response_model=CantinaPixKeyOut)
def get_pix_key(
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    eid = _eid(current_user)
    config = db.query(CantinaConfig).filter(CantinaConfig.escola_id == eid).first()
    if not config:
        return CantinaPixKeyOut(pix_key=None, pix_key_type=None)
    return CantinaPixKeyOut(pix_key=config.pix_key, pix_key_type=config.pix_key_type)


# ── Pedidos (checkout manual) ───────────────────────────────────────────────

class CantinaPedidoItemIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    produto_id: int
    quantidade: int = Field(gt=0, le=1000)


class CantinaPedidoCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    itens: List[CantinaPedidoItemIn] = Field(min_length=1, max_length=100)


class CantinaPedidoItemOut(BaseModel):
    produto_id: int
    nome: str
    valor: float
    quantidade: int


class CantinaPedidoOut(BaseModel):
    id: int
    escola_id: int
    usuario_id: int
    itens: List[CantinaPedidoItemOut]
    valor_total: float
    status: str
    criado_em: Optional[datetime] = None
    confirmado_em: Optional[datetime] = None
    confirmado_por: Optional[int] = None

    class Config:
        from_attributes = True


@router.post("/pedidos", response_model=CantinaPedidoOut)
def create_pedido(
    body: CantinaPedidoCreate,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
    _: Usuario = Depends(block_support_mode),
):
    eid = _eid(current_user)

    # Agrupa quantidades caso o mesmo produto apareca mais de uma vez no pedido.
    quantidades: dict[int, int] = {}
    for item in body.itens:
        quantidades[item.produto_id] = quantidades.get(item.produto_id, 0) + item.quantidade

    produto_ids = list(quantidades.keys())
    # Lock nas linhas de produto durante o pedido: sem isso, dois pedidos
    # concorrentes pelo ultimo item em estoque poderiam passar ambos na
    # checagem de disponibilidade e vender a mesma unidade duas vezes.
    produtos = db.query(CantinaProduto).filter(
        CantinaProduto.id.in_(produto_ids),
        CantinaProduto.escola_id == eid,
        CantinaProduto.ativo == True,
    ).with_for_update().all()
    produtos_por_id = {p.id: p for p in produtos}

    if len(produtos_por_id) != len(produto_ids):
        raise HTTPException(400, "Um ou mais produtos nao foram encontrados")

    itens_snapshot = []
    valor_total = 0.0
    for produto_id, quantidade in quantidades.items():
        produto = produtos_por_id[produto_id]
        if produto.quantidade_disponivel is not None and produto.quantidade_disponivel < quantidade:
            raise HTTPException(400, f"Quantidade indisponivel para o produto '{produto.nome}'")
        subtotal = round(produto.valor * quantidade, 2)
        valor_total += subtotal
        itens_snapshot.append({
            "produto_id": produto.id,
            "nome": produto.nome,
            "valor": produto.valor,
            "quantidade": quantidade,
        })

    for produto_id, quantidade in quantidades.items():
        produto = produtos_por_id[produto_id]
        if produto.quantidade_disponivel is not None:
            produto.quantidade_disponivel -= quantidade

    pedido = CantinaPedido(
        escola_id=eid,
        usuario_id=current_user.id,
        itens=itens_snapshot,
        valor_total=round(valor_total, 2),
        status="pendente",
    )
    db.add(pedido)
    db.commit()
    db.refresh(pedido)
    return pedido


@router.get("/pedidos", response_model=List[CantinaPedidoOut])
def list_pedidos(
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    eid = _eid(current_user)
    q = db.query(CantinaPedido).filter(CantinaPedido.escola_id == eid)
    if not can_access_coord_features(current_user):
        q = q.filter(CantinaPedido.usuario_id == current_user.id)
    return q.order_by(CantinaPedido.criado_em.desc()).all()


@router.put("/pedidos/{pedido_id}/confirmar", response_model=CantinaPedidoOut)
def confirmar_pedido(
    pedido_id: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("coordenador", "diretor")),
    _: Usuario = Depends(block_support_mode),
):
    eid = _eid(current_user)
    pedido = db.query(CantinaPedido).filter(
        CantinaPedido.id == pedido_id, CantinaPedido.escola_id == eid
    ).first()
    if not pedido:
        raise HTTPException(404, "Pedido nao encontrado")
    if pedido.status != "pendente":
        raise HTTPException(400, "Pedido ja foi processado")
    pedido.status = "pago_confirmado"
    pedido.confirmado_em = datetime.now(timezone.utc)
    pedido.confirmado_por = current_user.id
    db.commit()
    db.refresh(pedido)
    return pedido
