from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from database import get_db
from models.models import Auditoria, Escola, Usuario
from utils.security import get_current_user

router = APIRouter(tags=["Cantina"])


def _escola_id_for_user(user: Usuario):
    if user.escola_id:
        return user.escola_id
    if user.responsavel and user.responsavel.aluno and user.responsavel.aluno.usuario:
        return user.responsavel.aluno.usuario.escola_id
    return None


@router.get("/pix")
def get_pix_config(
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    escola_id = _escola_id_for_user(current_user)
    if not escola_id:
        return {"pix_chave": None, "escola_nome": None}
    escola = db.query(Escola).filter(Escola.id == escola_id, Escola.ativo == True).first()
    if not escola:
        raise HTTPException(404, "Escola nao encontrada")
    return {"pix_chave": escola.pix_chave, "escola_nome": escola.nome}


@router.post("/transacoes")
def registrar_transacao(
    body: dict,
    request: Request,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    valor = float(body.get("valor") or 0)
    if valor <= 0 or valor > 100:
        raise HTTPException(400, "Valor invalido")
    escola_id = _escola_id_for_user(current_user)
    db.add(Auditoria(
        escola_id=escola_id,
        usuario_id=current_user.id,
        acao="cantina_pix_credito",
        tabela_afetada="cantina",
        ip=request.client.host if request.client else None,
        dados_novos={
            "valor": valor,
            "aluno": body.get("aluno"),
            "metodo": body.get("metodo") or "pix",
            "status": "confirmado",
        },
    ))
    db.commit()
    return {"message": "Transacao registrada"}
