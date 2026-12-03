"""Alertas automaticos ao responsavel: preferencias e disparo da rotina diaria."""
import hmac
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from config import settings
from database import get_db
from models.models import Auditoria, Usuario
from services import alertas
from utils.security import block_support_mode, require_perfil

router = APIRouter(tags=["Alertas"])


class PreferenciasBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    desligados: List[str]


def _responsavel(usuario: Usuario):
    if not usuario.responsavel:
        raise HTTPException(404, "Cadastro de responsável não encontrado")
    return usuario.responsavel


@router.get("/preferencias")
def get_preferencias(current_user: Usuario = Depends(require_perfil("responsavel"))):
    desligados = set(_responsavel(current_user).alertas_desligados or [])
    return [
        {"tipo": tipo, "descricao": descricao, "ativo": tipo not in desligados}
        for tipo, descricao in alertas.TIPOS.items()
    ]


@router.put("/preferencias")
def put_preferencias(
    body: PreferenciasBody,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("responsavel")),
    _: Usuario = Depends(block_support_mode),
):
    invalidos = set(body.desligados) - set(alertas.TIPOS)
    if invalidos:
        raise HTTPException(400, "Tipo de alerta inválido")
    resp = _responsavel(current_user)
    resp.alertas_desligados = sorted(set(body.desligados))
    db.add(Auditoria(usuario_id=current_user.id, acao="alterar_alertas",
                     tabela_afetada="responsaveis", registro_id=resp.id,
                     dados_novos={"desligados": resp.alertas_desligados}))
    db.commit()
    return get_preferencias(current_user)


@router.post("/rodar", include_in_schema=False)
def rodar(request: Request, db: Session = Depends(get_db)):
    """Disparo manual/externo da rotina diaria (mesmo segredo do cron de backup)."""
    segredo = settings.BACKUP_CRON_SECRET
    enviado = request.headers.get("x-backup-secret") or ""
    if not segredo or not hmac.compare_digest(enviado, segredo):
        raise HTTPException(404, "Not Found")
    return alertas.rodar_alertas_diarios(db)
