import re
import logging
import uuid
from secrets import choice, compare_digest
from datetime import datetime, timedelta
from typing import Optional
from urllib.parse import urlparse

_ESCOLA_CODE_CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"


def gerar_codigo_escolar() -> str:
    b1 = "".join(choice(_ESCOLA_CODE_CHARS) for _ in range(4))
    b2 = "".join(choice(_ESCOLA_CODE_CHARS) for _ in range(4))
    return f"ES-{b1}-{b2}"


def codigo_escolar_valido(codigo: str) -> bool:
    return bool(codigo and re.match(r'^ES-[A-Z0-9]{4}-[A-Z0-9]{4}$', codigo))

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import FileResponse, RedirectResponse
from sqlalchemy import or_, func
from sqlalchemy.orm import Session, selectinload

from config import settings
from database import DATABASE_URL, get_db
from models.models import (
    Auditoria,
    CantinaConfig,
    ChatMensagem,
    Coordenador,
    Emprestimo,
    Escola,
    Frequencia,
    Laboratorio,
    Livro,
    Nota,
    Notificacao,
    AtualizacaoSistema,
    PerfilEnum,
    Professor,
    Turma,
    Usuario,
    Aluno,
    PlanoSistema,
    EscolaPlano,
    CronogramaAula,
    Responsavel,
    Comunicado,
    SuporteSessao,
    MFABackupCode,
)
from schemas.schemas import FinalizarSuporteRequest, SuporteEntrarRequest, AdminUsuarioCreate, ResetSenhaRequest, AtribuirEscolaRequest
from services.notificacoes import criar_notificacao
from utils.security import (
    block_support_mode, create_access_token, decode_token, hash_password, require_perfil,
    validate_email_domain, validate_nome_seguro, validate_email_formato, validate_senha_caracteres, validate_senha_forte,
    invalidate_user_sessions, get_current_user, verify_password,
)
from utils.planos import check_limite_plano, planos_da_escola

router = APIRouter(tags=["Admin"])
logger = logging.getLogger("atlas.admin_global")
admin_only = require_perfil("admin")

VISIBLE_USER_PERFIS = [
    PerfilEnum.diretor,
    PerfilEnum.coordenador,
    PerfilEnum.professor,
    PerfilEnum.aluno,
    PerfilEnum.responsavel,
]
AUDIT_VISIBLE_PERFIS = list(PerfilEnum)
PACOTE_REDES_SOCIAIS = "redes_sociais"
PACOTES_VALIDOS = {PACOTE_REDES_SOCIAIS}
SOCIAL_KEYS = ("instagram", "facebook", "tiktok", "whatsapp")
SCHOOL_CODE_CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
SUPORTE_PERFIS = [PerfilEnum.diretor, PerfilEnum.coordenador, PerfilEnum.professor, PerfilEnum.aluno, PerfilEnum.responsavel]




DEFAULT_PLANOS = [
    {
        "nome": "Starter", "descricao": "Plano inicial para escolas pequenas.",
        "valor_mensal": 299.0, "valor_anual": 2990.0,
        "limite_alunos": 300, "limite_professores": 30, "limite_responsaveis": 300,
        "limite_armazenamento_mb": 2048,
        "recursos": ["Comunicados", "Notas", "Frequência", "Documentos"],
        "ativo": True,
    },
    {
        "nome": "Pro", "descricao": "Plano recomendado para operação escolar completa.",
        "valor_mensal": 599.0, "valor_anual": 5990.0,
        "limite_alunos": 1000, "limite_professores": 100, "limite_responsaveis": 1000,
        "limite_armazenamento_mb": 10240,
        "recursos": ["Comunicados", "Notas", "Frequência", "Documentos", "Cantina", "Reservas", "Biblioteca"],
        "ativo": True,
    },
    {
        "nome": "Premium", "descricao": "Plano completo com recursos avançados e Atlas AI.",
        "valor_mensal": 999.0, "valor_anual": 9990.0,
        "limite_alunos": 3000, "limite_professores": 250, "limite_responsaveis": 3000,
        "limite_armazenamento_mb": 51200,
        "recursos": ["Comunicados", "Notas", "Frequência", "Documentos", "Cantina", "Reservas", "Biblioteca", "Patrimônio", "Saúde", "Atlas AI"],
        "ativo": True,
    },
]


def _seed_planos_if_empty(db: Session):
    if db.query(PlanoSistema).count() > 0:
        return
    for item in DEFAULT_PLANOS:
        db.add(PlanoSistema(**item))
    db.commit()


def _plano_out(p: PlanoSistema) -> dict:
    return {
        "id": p.id,
        "nome": p.nome,
        "descricao": p.descricao,
        "valor_mensal": p.valor_mensal,
        "valor_anual": p.valor_anual,
        "limite_alunos": p.limite_alunos,
        "limite_professores": p.limite_professores,
        "limite_responsaveis": p.limite_responsaveis,
        "limite_armazenamento_mb": p.limite_armazenamento_mb,
        "recursos": p.recursos or [],
        "links_sociais": p.links_sociais or {},
        "link_personalizado": p.link_personalizado or {},
        "posicoes_links": p.posicoes_links or [],
        "ativo": p.ativo,
        "created_at": p.created_at,
        "updated_at": p.updated_at,
    }


def _clean_plano_payload(body: dict, partial: bool = False) -> dict:
    payload = {}
    if not partial or "nome" in body:
        nome = (body.get("nome") or "").strip()
        if not nome:
            raise HTTPException(400, "Nome do plano e obrigatorio")
        payload["nome"] = nome
    if "descricao" in body:
        payload["descricao"] = (body.get("descricao") or "").strip() or None
    for field in ["valor_mensal", "valor_anual"]:
        if field in body:
            try:
                val = float(body.get(field) or 0)
            except (TypeError, ValueError):
                raise HTTPException(400, f"{field} invalido")
            if val < 0:
                raise HTTPException(400, f"{field} nao pode ser negativo")
            payload[field] = val
    for field in ["limite_alunos", "limite_professores", "limite_responsaveis", "limite_armazenamento_mb"]:
        if field in body:
            try:
                val = int(body.get(field) or 0)
            except (TypeError, ValueError):
                raise HTTPException(400, f"{field} invalido")
            if val < 0:
                raise HTTPException(400, f"{field} nao pode ser negativo")
            payload[field] = val
    if "recursos" in body:
        raw = body.get("recursos") or []
        if isinstance(raw, str):
            recursos = [x.strip() for x in raw.split(",") if x.strip()]
        elif isinstance(raw, list):
            recursos = [str(x).strip() for x in raw if str(x).strip()]
        else:
            raise HTTPException(400, "Recursos invalidos")
        payload["recursos"] = list(dict.fromkeys(recursos))
    if "links_sociais" in body:
        payload["links_sociais"] = _normalize_social_links(body.get("links_sociais"))
    if "link_personalizado" in body:
        lp = body.get("link_personalizado") or {}
        if not isinstance(lp, dict):
            raise HTTPException(400, "Link personalizado invalido")
        url = str(lp.get("url") or "").strip()
        titulo = str(lp.get("titulo") or "Link personalizado").strip()
        icone = str(lp.get("icone") or "").strip()
        if url:
            parsed = urlparse(url)
            if parsed.scheme not in {"http", "https"} or not parsed.netloc:
                raise HTTPException(400, "Link personalizado deve usar URL completa com http ou https")
            payload["link_personalizado"] = {"titulo": titulo, "url": url, "icone": icone}
        else:
            payload["link_personalizado"] = {}
    if "posicoes_links" in body:
        raw = body.get("posicoes_links") or []
        if not isinstance(raw, list):
            raise HTTPException(400, "Posicoes de links invalidas")
        validas = {"dashboard_aluno", "dashboard_diretor", "dashboard_coordenador", "dashboard_responsavel", "atalhos", "banner"}
        payload["posicoes_links"] = [x for x in raw if x in validas]
    if "ativo" in body:
        payload["ativo"] = bool(body.get("ativo"))
    return payload


def _digits(value: str | None) -> str:
    return re.sub(r"\D", "", value or "")


def _format_cnpj(digits: str) -> str:
    return f"{digits[:2]}.{digits[2:5]}.{digits[5:8]}/{digits[8:12]}-{digits[12:]}"


def _is_valid_cnpj(value: str | None) -> bool:
    digits = _digits(value)
    if len(digits) != 14 or digits == digits[0] * 14:
        return False

    def calc_digit(base: str, weights: list[int]) -> str:
        total = sum(int(n) * w for n, w in zip(base, weights))
        rest = total % 11
        return "0" if rest < 2 else str(11 - rest)

    d1 = calc_digit(digits[:12], [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])
    d2 = calc_digit(digits[:12] + d1, [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])
    return digits[-2:] == d1 + d2


def _normalize_social_links(raw_links) -> dict:
    links = {}
    source = raw_links if isinstance(raw_links, dict) else {}
    for key in SOCIAL_KEYS:
        value = str(source.get(key) or "").strip()
        if not value:
            links[key] = None
            continue
        parsed = urlparse(value)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise HTTPException(400, f"Link de {key} invalido. Use URL completa com http ou https.")
        links[key] = value
    return links


def _normalize_pacotes(raw_pacotes) -> list[str]:
    if raw_pacotes is None:
        return []
    if not isinstance(raw_pacotes, list):
        raise HTTPException(400, "Pacotes invalidos")
    pacotes = []
    for item in raw_pacotes:
        pacote = str(item or "").strip().lower()
        if not pacote:
            continue
        if pacote not in PACOTES_VALIDOS:
            raise HTTPException(400, f"Pacote invalido: {pacote}")
        if pacote not in pacotes:
            pacotes.append(pacote)
    return pacotes


def gerar_codigo_escolar() -> str:
    bloco1 = "".join(choice(SCHOOL_CODE_CHARS) for _ in range(4))
    bloco2 = "".join(choice(SCHOOL_CODE_CHARS) for _ in range(4))
    return f"ES-{bloco1}-{bloco2}"


def codigo_escolar_valido(codigo: str | None) -> bool:
    return bool(re.fullmatch(r"ES-[A-Z0-9]{4}-[A-Z0-9]{4}", (codigo or "").strip().upper()))


def gerar_codigo_escolar_unico(db: Session) -> str:
    for _ in range(30):
        codigo = gerar_codigo_escolar()
        if not db.query(Escola).filter(Escola.codigo == codigo).first():
            return codigo
    raise HTTPException(500, "Nao foi possivel gerar codigo escolar")


def _clean_escola_payload(body: dict, partial: bool = False) -> dict:
    payload = {}

    if not partial or "nome" in body:
        nome = (body.get("nome") or "").strip()
        if not nome:
            raise HTTPException(400, "Nome da escola e obrigatorio")
        payload["nome"] = nome

    if "cnpj" in body:
        raw_cnpj = (body.get("cnpj") or "").strip()
        if raw_cnpj:
            if len(raw_cnpj) > 18:
                raise HTTPException(400, "CNPJ deve ter no maximo 18 caracteres")
            if not _is_valid_cnpj(raw_cnpj):
                raise HTTPException(400, "CNPJ invalido")
            payload["cnpj"] = _format_cnpj(_digits(raw_cnpj))
        else:
            payload["cnpj"] = None

    if "telefone" in body:
        raw_tel = (body.get("telefone") or "").strip()
        digits = _digits(raw_tel)
        if raw_tel:
            if len(raw_tel) > 20:
                raise HTTPException(400, "Telefone deve ter no maximo 20 caracteres")
            if len(digits) not in (10, 11):
                raise HTTPException(400, "Telefone deve ter DDD e 10 ou 11 digitos")
        payload["telefone"] = raw_tel or None

    if "email_contato" in body:
        email = (body.get("email_contato") or "").strip().lower()
        if email and not validate_email_domain(email):
            raise HTTPException(400, "E-mail de contato deve terminar com @escola.pr.gov.br")
        payload["email_contato"] = email or None

    for field in ["cidade", "endereco", "plano"]:
        if field in body:
            payload[field] = (body.get(field) or "").strip() or None

    if "estado" in body:
        estado = (body.get("estado") or "").strip().upper()
        if estado and len(estado) != 2:
            raise HTTPException(400, "UF deve ter 2 caracteres")
        payload["estado"] = estado or None

    if "max_alunos" in body:
        try:
            max_alunos = int(body.get("max_alunos") or 500)
        except (TypeError, ValueError):
            raise HTTPException(400, "Maximo de alunos invalido")
        if max_alunos < 1:
            raise HTTPException(400, "Maximo de alunos deve ser maior que zero")
        payload["max_alunos"] = max_alunos

    if "pacotes" in body:
        payload["pacotes"] = _normalize_pacotes(body.get("pacotes"))

    if "pacote_redes_sociais_links" in body:
        payload["pacote_redes_sociais_links"] = _normalize_social_links(body.get("pacote_redes_sociais_links"))

    pacotes = payload.get("pacotes")
    links = payload.get("pacote_redes_sociais_links")
    if pacotes is not None:
        if PACOTE_REDES_SOCIAIS not in pacotes:
            payload["pacote_redes_sociais_links"] = None
        elif links is None and not partial:
            payload["pacote_redes_sociais_links"] = _normalize_social_links({})

    return payload


def _log(db: Session, user: Usuario, acao: str, tabela: str, registro_id: int | None = None, dados_novos: dict | None = None):
    db.add(Auditoria(
        usuario_id=user.id,
        acao=acao,
        tabela_afetada=tabela,
        registro_id=registro_id,
        dados_novos=dados_novos,
    ))


def _log_user_active_change(db: Session, current_user: Usuario, target_user: Usuario, origem: str) -> None:
    ativo = bool(target_user.ativo)
    _log(db, current_user, "usuario_ativado" if ativo else "usuario_desativado", "usuarios", target_user.id, {
        "usuario_afetado_id": target_user.id,
        "ativo": ativo,
        "origem": origem,
        "motivo": "reativacao_administrativa" if ativo else "desativacao_administrativa",
    })
    logger.info(
        "usuario_active_changed origem=%s actor_id=%s target_user_id=%s ativo=%s",
        origem,
        current_user.id,
        target_user.id,
        ativo,
    )


def _school_director(db: Session, escola_id: int):
    diretor = (
        db.query(Usuario)
        .filter(Usuario.escola_id == escola_id, Usuario.perfil == PerfilEnum.diretor)
        .order_by(Usuario.nome)
        .first()
    )
    if diretor:
        return diretor
    return (
        db.query(Usuario)
        .filter(Usuario.escola_id == escola_id, Usuario.perfil == PerfilEnum.coordenador)
        .order_by(Usuario.nome)
        .first()
    )


def _last_access_bulk(db: Session, user_ids: list[int], action: str) -> dict:
    """Ultimo acesso (login/logout) de varios usuarios em uma unica query,
    evitando N+1 no dashboard admin (antes rodava 2 queries por escola)."""
    if not user_ids:
        return {}
    rows = (
        db.query(Auditoria.usuario_id, func.max(Auditoria.created_at))
        .filter(Auditoria.usuario_id.in_(user_ids), Auditoria.acao == action)
        .group_by(Auditoria.usuario_id)
        .all()
    )
    return dict(rows)


def _support_user_payload(user: Usuario) -> dict:
    turma = user.aluno.turma if user.aluno else None
    return {
        "id": user.id,
        "nome": user.nome,
        "email": user.email,
        "perfil": user.perfil.value,
        "escola_id": user.escola_id,
        "escola_nome": user.escola.nome if user.escola else None,
        "turma": turma.nome if turma else None,
        "matricula": user.aluno.matricula if user.aluno else None,
    }


def _finalizar_suporte_e_restaurar_admin(
    request: Request,
    response: Response,
    db: Session,
    suporte_sessao_id: Optional[int] = None,
):
    from routers.auth import ACCESS_COOKIE, SUPPORT_RETURN_COOKIE, _build_token_response, _set_auth_cookies, _store_refresh_token

    return_token = request.cookies.get(SUPPORT_RETURN_COOKIE)
    if not return_token:
        raise HTTPException(401, "Sessao original do admin nao encontrada")
    payload = decode_token(return_token)
    if not payload.get("support_return"):
        raise HTTPException(401, "Sessao original do admin invalida")

    sessao_id = int(suporte_sessao_id or payload.get("suporte_sessao_id") or 0)
    access_token = request.cookies.get(ACCESS_COOKIE)
    if access_token:
        try:
            access_payload = decode_token(access_token)
        except HTTPException:
            access_payload = None
        if access_payload and access_payload.get("modo_suporte"):
            token_sessao_id = int(access_payload.get("suporte_sessao_id") or 0)
            if token_sessao_id and sessao_id and token_sessao_id != sessao_id:
                raise HTTPException(400, "Sessao de suporte invalida")

    admin_id = int(payload.get("sub") or 0)
    admin = db.query(Usuario).filter(Usuario.id == admin_id, Usuario.perfil == PerfilEnum.admin, Usuario.ativo == True).first()
    if not admin:
        raise HTTPException(404, "Admin original nao encontrado")

    sessao = (
        db.query(SuporteSessao)
        .filter(SuporteSessao.id == sessao_id, SuporteSessao.admin_id == admin.id)
        .first()
    )
    if not sessao:
        raise HTTPException(404, "Sessao de suporte nao encontrada")
    # O cookie de retorno vale uma vez so: reenviar depois de finalizado nao
    # pode gerar outra sessao de admin.
    if sessao.finalizado_em:
        raise HTTPException(401, "Sessao de suporte ja finalizada. Faca login novamente.")
    # Se as sessoes do admin foram invalidadas (troca de senha, logout geral)
    # depois de entrar em suporte, o cookie de retorno tambem perde validade.
    if int(payload.get("session_version") or 0) != int(getattr(admin, "session_version", 0) or 0):
        raise HTTPException(401, "Sessao do admin expirada. Faca login novamente.")
    sessao.finalizado_em = datetime.utcnow()
    usuario_suporte = db.query(Usuario).filter(Usuario.id == sessao.usuario_id).first()

    db.add(Auditoria(
        usuario_id=admin.id,
        escola_id=usuario_suporte.escola_id if usuario_suporte else None,
        acao="suporte_finalizado",
        tabela_afetada="suporte_sessoes",
        registro_id=sessao.id,
        ip=request.client.host if request.client else None,
        dados_novos={"usuario_id": sessao.usuario_id},
    ))
    # O refresh devolvido ao admin precisa existir no banco (nova familia, como
    # no login); senao a sessao cai no proximo refresh apos sair do suporte.
    tokens = _build_token_response(admin)
    _store_refresh_token(
        db, admin, tokens.refresh_token, str(uuid.uuid4()),
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )
    db.commit()

    _set_auth_cookies(response, tokens, admin)
    response.delete_cookie(
        SUPPORT_RETURN_COOKIE,
        httponly=True,
        secure=settings.cookie_secure(),
        samesite=settings.cookie_samesite(),
        path="/",
    )
    return {"message": "Sessao de suporte finalizada"}


@router.get("/dashboard")
def get_dashboard(db: Session = Depends(get_db), _=Depends(admin_only)):
    ontem = datetime.utcnow() - timedelta(days=1)
    escolas = db.query(Escola).order_by(Escola.nome).limit(50).all()

    diretores_por_escola = {}
    if escolas:
        escola_ids = [e.id for e in escolas]

        diretores_raw = (
            db.query(Usuario)
            .filter(Usuario.escola_id.in_(escola_ids), Usuario.perfil == PerfilEnum.diretor)
            .all()
        )
        for diretor in diretores_raw:
            if diretor.escola_id not in diretores_por_escola:
                diretores_por_escola[diretor.escola_id] = diretor

        if not diretores_por_escola:
            coordenadores_raw = (
                db.query(Usuario)
                .filter(Usuario.escola_id.in_(escola_ids), Usuario.perfil == PerfilEnum.coordenador)
                .all()
            )
            for coordenador in coordenadores_raw:
                if coordenador.escola_id not in diretores_por_escola:
                    diretores_por_escola[coordenador.escola_id] = coordenador

    diretor_ids = [d.id for d in diretores_por_escola.values()]
    ultimo_login_por_usuario = _last_access_bulk(db, diretor_ids, "login")
    ultimo_logout_por_usuario = _last_access_bulk(db, diretor_ids, "logout")

    escola_cards = []
    for escola in escolas:
        diretor = diretores_por_escola.get(escola.id)
        escola_cards.append({
            "id": escola.id,
            "nome": escola.nome,
            "ativo": escola.ativo,
            "diretor_nome": diretor.nome if diretor else None,
            "diretor_email": diretor.email if diretor else None,
            "ultimo_login": ultimo_login_por_usuario.get(diretor.id) if diretor else None,
            "ultimo_logout": ultimo_logout_por_usuario.get(diretor.id) if diretor else None,
        })

    return {
        "total_escolas": db.query(Escola).count(),
        "escolas_ativas": db.query(Escola).filter(Escola.ativo == True).count(),
        "acoes_hoje": db.query(Auditoria).filter(Auditoria.created_at >= ontem).count(),
        "total_contas": db.query(Usuario).count(),
        "cadastros_24h": db.query(Usuario).filter(Usuario.created_at >= ontem).count(),
        "escolas": escola_cards,
    }


@router.get("/escolas")
def list_escolas(db: Session = Depends(get_db), _=Depends(admin_only)):
    escolas = db.query(Escola).order_by(Escola.nome).all()

    usuarios_por_escola = {}
    alunos_por_escola = {}
    diretores_por_escola = {}

    if escolas:
        escola_ids = [e.id for e in escolas]

        usuarios_raw = (
            db.query(Usuario.escola_id, func.count(Usuario.id))
            .filter(Usuario.escola_id.in_(escola_ids), Usuario.perfil.in_(VISIBLE_USER_PERFIS))
            .group_by(Usuario.escola_id)
            .all()
        )
        usuarios_por_escola = {escola_id: count for escola_id, count in usuarios_raw}

        alunos_raw = (
            db.query(Usuario.escola_id, func.count(Aluno.id))
            .join(Usuario, Aluno.usuario_id == Usuario.id)
            .filter(Usuario.escola_id.in_(escola_ids))
            .group_by(Usuario.escola_id)
            .all()
        )
        alunos_por_escola = {escola_id: count for escola_id, count in alunos_raw}

        diretores_raw = (
            db.query(Usuario)
            .filter(Usuario.escola_id.in_(escola_ids), Usuario.perfil == PerfilEnum.diretor)
            .all()
        )
        for diretor in diretores_raw:
            if diretor.escola_id not in diretores_por_escola:
                diretores_por_escola[diretor.escola_id] = diretor

        if not diretores_por_escola:
            coordenadores_raw = (
                db.query(Usuario)
                .filter(Usuario.escola_id.in_(escola_ids), Usuario.perfil == PerfilEnum.coordenador)
                .all()
            )
            for coordenador in coordenadores_raw:
                if coordenador.escola_id not in diretores_por_escola:
                    diretores_por_escola[coordenador.escola_id] = coordenador

    result = []
    for e in escolas:
        diretor = diretores_por_escola.get(e.id)
        result.append({
            "id": e.id,
            "nome": e.nome,
            "cnpj": e.cnpj,
            "cidade": e.cidade,
            "estado": e.estado,
            "plano": e.plano,
            "pacotes": list(e.pacotes or []),
            "pacote_redes_sociais_links": e.pacote_redes_sociais_links,
            "max_alunos": e.max_alunos,
            "ativo": e.ativo,
            "email_contato": e.email_contato,
            "telefone": e.telefone,
            "created_at": e.created_at,
            "total_usuarios": usuarios_por_escola.get(e.id, 0),
            "total_alunos": alunos_por_escola.get(e.id, 0),
            "diretor_nome": diretor.nome if diretor else None,
            "diretor_email": diretor.email if diretor else None,
        })
    return result


@router.post("/escolas")
def create_escola(body: dict, db: Session = Depends(get_db), current_user: Usuario = Depends(admin_only)):
    payload = _clean_escola_payload(body)
    if payload.get("cnpj") and db.query(Escola).filter(Escola.cnpj == payload["cnpj"]).first():
        raise HTTPException(400, "CNPJ ja cadastrado")

    # Auto-gera código único no formato ES-XXXX-XXXX
    for _ in range(30):
        codigo = gerar_codigo_escolar()
        if not db.query(Escola).filter(Escola.codigo == codigo).first():
            payload["codigo"] = codigo
            break
    else:
        raise HTTPException(500, "Nao foi possivel gerar codigo unico para a escola.")

    escola = Escola(**payload)
    db.add(escola)
    db.flush()
    _log(db, current_user, "create", "escolas", escola.id, {
        "nome": escola.nome,
        "codigo": escola.codigo,
        "pacotes": escola.pacotes or [],
    })
    db.commit()
    db.refresh(escola)
    return {"id": escola.id, "nome": escola.nome}


@router.put("/escolas/{escola_id}")
def update_escola(escola_id: int, body: dict, db: Session = Depends(get_db), current_user: Usuario = Depends(admin_only)):
    escola = db.query(Escola).filter(Escola.id == escola_id).first()
    if not escola:
        raise HTTPException(404, "Escola nao encontrada")
    payload = _clean_escola_payload(body, partial=True)
    if "cnpj" in payload and payload["cnpj"]:
        exists = db.query(Escola).filter(Escola.cnpj == payload["cnpj"], Escola.id != escola_id).first()
        if exists:
            raise HTTPException(400, "CNPJ ja cadastrado")
    for field, value in payload.items():
        setattr(escola, field, value)
    _log(db, current_user, "update", "escolas", escola.id, payload)
    db.commit()
    return {"message": "Escola atualizada"}


@router.put("/escolas/{escola_id}/toggle")
def toggle_escola(escola_id: int, db: Session = Depends(get_db), current_user: Usuario = Depends(admin_only)):
    escola = db.query(Escola).filter(Escola.id == escola_id).first()
    if not escola:
        raise HTTPException(404, "Escola nao encontrada")
    escola.ativo = not escola.ativo
    _log(db, current_user, "update", "escolas", escola.id, {"ativo": escola.ativo})
    db.commit()
    return {"ativo": escola.ativo, "nome": escola.nome}


@router.delete("/escolas/{escola_id}")
def delete_escola(escola_id: int, db: Session = Depends(get_db), current_user: Usuario = Depends(admin_only)):
    escola = db.query(Escola).filter(Escola.id == escola_id).first()
    if not escola:
        raise HTTPException(404, "Escola nao encontrada")
    usuarios_vinculados = db.query(Usuario).filter(Usuario.escola_id == escola_id).count()
    if usuarios_vinculados:
        raise HTTPException(
            400,
            "Nao e possivel excluir: existem usuarios vinculados a esta escola. Desative-a em vez de excluir.",
        )
    db.query(EscolaPlano).filter(EscolaPlano.escola_id == escola_id).delete()
    nome = escola.nome
    _log(db, current_user, "delete", "escolas", escola.id, {"nome": nome})
    db.delete(escola)
    db.commit()
    return {"message": "Escola excluida"}


@router.post("/escolas/{escola_id}/planos-adicionais")
def vincular_plano_adicional(escola_id: int, body: dict, db: Session = Depends(get_db), current_user: Usuario = Depends(admin_only)):
    escola = db.query(Escola).filter(Escola.id == escola_id).first()
    if not escola:
        raise HTTPException(404, "Escola nao encontrada")
    plano_id = body.get("plano_id")
    plano = db.query(PlanoSistema).filter(PlanoSistema.id == plano_id).first()
    if not plano:
        raise HTTPException(404, "Plano nao encontrado")
    if escola.plano == plano.nome:
        raise HTTPException(400, "Este plano ja e o plano principal da escola")
    if db.query(EscolaPlano).filter(EscolaPlano.escola_id == escola_id, EscolaPlano.plano_id == plano_id).first():
        raise HTTPException(400, "Este plano adicional ja esta vinculado a escola")
    vinculo = EscolaPlano(escola_id=escola_id, plano_id=plano_id)
    db.add(vinculo)
    _log(db, current_user, "create", "escola_planos", escola_id, {"plano_id": plano_id, "plano_nome": plano.nome})
    db.commit()
    return {"message": f"Plano '{plano.nome}' vinculado a escola. Os limites foram somados ao plano principal."}


@router.delete("/escolas/{escola_id}/planos-adicionais/{vinculo_id}")
def desvincular_plano_adicional(escola_id: int, vinculo_id: int, db: Session = Depends(get_db), current_user: Usuario = Depends(admin_only)):
    vinculo = db.query(EscolaPlano).filter(EscolaPlano.id == vinculo_id, EscolaPlano.escola_id == escola_id).first()
    if not vinculo:
        raise HTTPException(404, "Vinculo nao encontrado")
    _log(db, current_user, "delete", "escola_planos", escola_id, {"plano_id": vinculo.plano_id})
    db.delete(vinculo)
    db.commit()
    return {"message": "Plano adicional removido da escola."}


CANTINA_PIX_KEY_TYPES = {"cpf", "cnpj", "email", "telefone", "aleatoria"}


@router.get("/cantinas/{escola_id}/pix-key")
def get_cantina_pix_key(escola_id: int, db: Session = Depends(get_db), current_user: Usuario = Depends(admin_only)):
    escola = db.query(Escola).filter(Escola.id == escola_id).first()
    if not escola:
        raise HTTPException(404, "Escola nao encontrada")
    config = db.query(CantinaConfig).filter(CantinaConfig.escola_id == escola_id).first()
    if not config:
        return {"escola_id": escola_id, "pix_key": None, "pix_key_type": None, "updated_by": None, "updated_at": None}
    return {
        "escola_id": escola_id,
        "pix_key": config.pix_key,
        "pix_key_type": config.pix_key_type,
        "updated_by": config.updated_by,
        "updated_at": config.updated_at,
    }


@router.put("/cantinas/{escola_id}/pix-key")
def update_cantina_pix_key(
    escola_id: int,
    body: dict,
    request: Request,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(admin_only),
    _: Usuario = Depends(block_support_mode),
):
    # Reautenticacao (step-up): alterar a chave Pix de uma escola e uma acao
    # financeira sensivel - estar logado como admin nao basta, a senha atual
    # do proprio admin precisa ser reconfirmada no momento da troca. A senha e
    # validada ANTES de qualquer consulta a escola, para que uma senha errada
    # sempre responda com o mesmo erro, sem vazar se o escola_id e valido.
    senha = body.get("senha")
    if not senha or not verify_password(senha, current_user.senha_hash):
        raise HTTPException(status_code=403, detail="Senha incorreta")

    pix_key = (body.get("pix_key") or "").strip()
    pix_key_type = (body.get("pix_key_type") or "").strip().lower()
    if not pix_key:
        raise HTTPException(400, "Chave Pix e obrigatoria")
    if pix_key_type not in CANTINA_PIX_KEY_TYPES:
        raise HTTPException(400, "Tipo de chave Pix invalido")
    if len(pix_key) > 200:
        raise HTTPException(400, "Chave Pix invalida")

    escola = db.query(Escola).filter(Escola.id == escola_id).first()
    if not escola:
        raise HTTPException(404, "Escola nao encontrada")

    config = db.query(CantinaConfig).filter(CantinaConfig.escola_id == escola_id).first()
    if not config:
        config = CantinaConfig(escola_id=escola_id)
        db.add(config)
    config.pix_key = pix_key
    config.pix_key_type = pix_key_type
    config.updated_by = current_user.id
    config.updated_at = datetime.utcnow()

    db.add(Auditoria(
        escola_id=escola_id,
        usuario_id=current_user.id,
        acao="admin_altera_pix_cantina",
        dados_novos={"escola_id": escola_id, "pix_key_type": pix_key_type, "pix_key": pix_key},
        ip=getattr(getattr(request, "client", None), "host", None),
    ))
    db.commit()
    return {"message": "Chave Pix da cantina atualizada"}


@router.get("/escolas/{escola_id}")
def get_escola_detail(escola_id: int, db: Session = Depends(get_db), _=Depends(admin_only)):
    escola = db.query(Escola).filter(Escola.id == escola_id).first()
    if not escola:
        raise HTTPException(404, "Escola nao encontrada")

    usuarios = (
        db.query(Usuario)
        .filter(Usuario.escola_id == escola_id, Usuario.perfil.in_(VISIBLE_USER_PERFIS))
        .order_by(Usuario.nome)
        .all()
    )
    total_alunos = (
        db.query(Aluno).join(Usuario, Aluno.usuario_id == Usuario.id)
        .filter(Usuario.escola_id == escola_id).count()
    )
    total_profs = (
        db.query(Professor).join(Usuario, Professor.usuario_id == Usuario.id)
        .filter(Usuario.escola_id == escola_id).count()
    )
    diretor = _school_director(db, escola_id)

    vinculos = (
        db.query(EscolaPlano, PlanoSistema)
        .join(PlanoSistema, PlanoSistema.id == EscolaPlano.plano_id)
        .filter(EscolaPlano.escola_id == escola_id)
        .all()
    )
    planos_adicionais = [
        {"vinculo_id": v.id, "plano_id": p.id, "nome": p.nome,
         "limite_alunos": p.limite_alunos, "limite_professores": p.limite_professores,
         "limite_responsaveis": p.limite_responsaveis}
        for v, p in vinculos
    ]
    todos_planos = planos_da_escola(db, escola_id)
    limites_totais = {
        "alunos": sum(p.limite_alunos or 0 for p in todos_planos),
        "professores": sum(p.limite_professores or 0 for p in todos_planos),
        "responsaveis": sum(p.limite_responsaveis or 0 for p in todos_planos),
    }

    return {
        "id": escola.id,
        "nome": escola.nome,
        "cnpj": escola.cnpj,
        "cidade": escola.cidade,
        "estado": escola.estado,
        "endereco": escola.endereco,
        "telefone": escola.telefone,
        "email_contato": escola.email_contato,
        "plano": escola.plano,
        "planos_adicionais": planos_adicionais,
        "limites_totais": limites_totais,
        "pacotes": list(escola.pacotes or []),
        "pacote_redes_sociais_links": escola.pacote_redes_sociais_links,
        "max_alunos": escola.max_alunos,
        "ativo": escola.ativo,
        "created_at": escola.created_at,
        "diretor_nome": diretor.nome if diretor else None,
        "diretor_email": diretor.email if diretor else None,
        "metricas": {
            "total_usuarios": len(usuarios),
            "total_alunos": total_alunos,
            "total_professores": total_profs,
        },
        "usuarios": [
            {
                "id": u.id,
                "nome": u.nome,
                "email": u.email,
                "perfil": u.perfil.value,
                "ativo": u.ativo,
                "created_at": u.created_at,
            }
            for u in usuarios
        ],
    }


@router.get("/suporte/usuarios")
def list_usuarios_suporte(
    escola_id: Optional[int] = None,
    perfil: Optional[str] = None,
    search: Optional[str] = None,
    db: Session = Depends(get_db),
    _=Depends(admin_only),
):
    query = (
        db.query(Usuario)
        .filter(Usuario.perfil.in_(SUPORTE_PERFIS), Usuario.ativo == True)
    )
    if escola_id:
        query = query.filter(Usuario.escola_id == escola_id)
    if perfil:
        if perfil not in {item.value for item in SUPORTE_PERFIS}:
            return []
        query = query.filter(Usuario.perfil == PerfilEnum(perfil))
    if search:
        like = f"%{search.strip()}%"
        query = (
            query.outerjoin(Aluno, Aluno.usuario_id == Usuario.id)
            .outerjoin(Turma, Turma.id == Aluno.turma_id)
            .filter(
                or_(
                    Usuario.nome.ilike(like),
                    Usuario.email.ilike(like),
                    Aluno.matricula.ilike(like),
                    Turma.nome.ilike(like),
                )
            )
        )

    usuarios = query.order_by(Usuario.nome).limit(200).all()
    return [_support_user_payload(user) for user in usuarios]


@router.post("/suporte/entrar-como/{user_id}")
def entrar_como_usuario(
    user_id: int,
    body: SuporteEntrarRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(admin_only),
):
    from routers.auth import REFRESH_COOKIE, _cookie_secure, _cookie_samesite, _set_access_cookie, _set_support_return_cookie

    target = db.query(Usuario).filter(Usuario.id == user_id, Usuario.ativo == True).first()
    if not target:
        raise HTTPException(404, "Usuario nao encontrado")
    if target.perfil == PerfilEnum.admin:
        raise HTTPException(403, "Nao e permitido entrar como outro admin")
    if target.perfil not in SUPORTE_PERFIS:
        raise HTTPException(403, "Perfil nao permitido para modo suporte")

    sessao = SuporteSessao(
        admin_id=current_user.id,
        usuario_id=target.id,
        perfil=target.perfil.value,
        motivo=(body.motivo or "").strip() or None,
        ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )
    db.add(sessao)
    db.flush()

    support_minutes = 30
    support_token = create_access_token(
        {
            "sub": str(target.id),
            "perfil": target.perfil.value,
            "escola_id": target.escola_id,
            "modo_suporte": True,
            # get_current_user compara session_version: sem isso o modo
            # suporte falhava para quem ja trocou a senha/teve sessoes revogadas.
            "session_version": int(getattr(target, "session_version", 0) or 0),
            "impersonated_by": str(current_user.id),
            "suporte_sessao_id": str(sessao.id),
        },
        expires_delta=timedelta(minutes=support_minutes),
    )
    return_token = create_access_token(
        {
            "sub": str(current_user.id),
            "perfil": current_user.perfil.value,
            "escola_id": current_user.escola_id,
            "support_return": True,
            "session_version": int(getattr(current_user, "session_version", 0) or 0),
            "suporte_sessao_id": str(sessao.id),
        },
        expires_delta=timedelta(minutes=support_minutes + 15),
    )

    _set_access_cookie(response, support_token, support_minutes * 60)
    # O cookie de refresh do admin e apagado abaixo; revoga tambem o registro
    # no banco para nao deixar a familia valida (agora dura dias, nao 10 min).
    # Ao finalizar o suporte o admin recebe uma familia nova.
    old_refresh = request.cookies.get(REFRESH_COOKIE)
    if old_refresh:
        from models.models import RefreshToken
        from routers.auth import _revoke_family
        from utils.security import hash_token
        old_rt = db.query(RefreshToken).filter(RefreshToken.token_hash == hash_token(old_refresh)).first()
        if old_rt and old_rt.usuario_id == current_user.id:
            _revoke_family(db, old_rt.family_id)
    response.delete_cookie(
        REFRESH_COOKIE,
        httponly=True,
        secure=_cookie_secure(),
        samesite=_cookie_samesite(),
        path="/",
    )
    _set_support_return_cookie(response, return_token, (support_minutes + 15) * 60)
    db.add(Auditoria(
        usuario_id=current_user.id,
        escola_id=target.escola_id,
        acao="suporte_iniciado",
        tabela_afetada="suporte_sessoes",
        registro_id=sessao.id,
        ip=request.client.host if request.client else None,
        dados_novos={"usuario_id": target.id, "perfil": target.perfil.value},
    ))
    db.commit()
    return {
        "token_type": "bearer",
        "suporte_sessao_id": sessao.id,
        "user": _support_user_payload(target),
    }


@router.post("/suporte/finalizar")
def finalizar_suporte(
    body: FinalizarSuporteRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    return _finalizar_suporte_e_restaurar_admin(request, response, db, body.suporte_sessao_id)


def _safe_redirect_target(redirect_to: Optional[str]) -> str:
    """Só permite redirecionar para origens conhecidas do frontend, nunca para URL arbitraria."""
    if not redirect_to:
        return settings.FRONTEND_URL
    parsed = urlparse(redirect_to)
    if not parsed.scheme or not parsed.netloc:
        return settings.FRONTEND_URL
    target_origin = f"{parsed.scheme}://{parsed.netloc}"
    allowed_origins = {urlparse(o).scheme + "://" + urlparse(o).netloc for o in settings.cors_origins() if o and o != "null"}
    if target_origin not in allowed_origins:
        return settings.FRONTEND_URL
    return redirect_to


@router.get("/suporte/finalizar-redirect")
def finalizar_suporte_redirect(
    request: Request,
    redirect_to: Optional[str] = None,
    db: Session = Depends(get_db),
):
    response = RedirectResponse(url=_safe_redirect_target(redirect_to), status_code=303)
    _finalizar_suporte_e_restaurar_admin(request, response, db)
    return response


@router.get("/usuarios")
def list_usuarios(
    escola_id: Optional[int] = None,
    perfil: Optional[str] = None,
    q: Optional[str] = None,
    db: Session = Depends(get_db),
    _=Depends(admin_only),
):
    query = db.query(Usuario).filter(Usuario.perfil.in_(VISIBLE_USER_PERFIS))
    if escola_id:
        query = query.filter(Usuario.escola_id == escola_id)
    if perfil:
        if perfil == "admin":
            return []
        query = query.filter(Usuario.perfil == perfil)
    if q:
        term = q.strip()
        lowered = term.lower()
        if lowered.startswith("id:") and _digits(term):
            query = query.filter(Usuario.id == int(_digits(term)))
        elif lowered.startswith("escola:") and _digits(term):
            query = query.filter(Usuario.escola_id == int(_digits(term)))
        elif lowered.startswith("turma:") and _digits(term):
            aluno_ids = [
                row[0] for row in db.query(Aluno.usuario_id)
                .filter(Aluno.turma_id == int(_digits(term)))
                .all()
            ]
            query = query.filter(Usuario.id.in_(aluno_ids or [0]))
        elif lowered.startswith("professor:") and _digits(term):
            prof = db.query(Professor).filter(Professor.id == int(_digits(term))).first()
            query = query.filter(Usuario.id == (prof.usuario_id if prof else 0))
        elif term.isdigit():
            numeric_id = int(term)
            query = query.filter(
                (Usuario.id == numeric_id) |
                (Usuario.escola_id == numeric_id)
            )
        else:
            like = f"%{term}%"
            query = query.filter(Usuario.nome.ilike(like) | Usuario.email.ilike(like))

    usuarios = query.order_by(Usuario.nome).limit(300).all()
    return [
        {
            "id": u.id,
            "nome": u.nome,
            "email": u.email,
            "perfil": u.perfil.value,
            "ativo": u.ativo,
            "escola_id": u.escola_id,
            "created_at": u.created_at,
        }
        for u in usuarios
    ]


@router.get("/diretores")
def list_diretores(db: Session = Depends(get_db), _=Depends(admin_only)):
    """Visao de conformidade MFA dos diretores. Nunca expoe o segredo TOTP -
    o cadastro (QR/segredo) e feito pelo proprio diretor em /mfa/setup;
    o admin so enxerga status, pois conhecer o segredo de outra pessoa
    anularia o proposito do segundo fator."""
    diretores = (
        db.query(Usuario)
        .filter(Usuario.perfil == PerfilEnum.diretor)
        .order_by(Usuario.nome)
        .all()
    )
    escola_ids = {d.escola_id for d in diretores if d.escola_id}
    escolas = {
        e.id: e.nome for e in db.query(Escola).filter(Escola.id.in_(escola_ids or [0])).all()
    }
    return [
        {
            "id": d.id,
            "nome": d.nome,
            "email": d.email,
            "escola_id": d.escola_id,
            "escola_nome": escolas.get(d.escola_id),
            "ativo": d.ativo,
            "mfa_enabled": bool(d.mfa_enabled),
        }
        for d in diretores
    ]


@router.post("/diretores/{user_id}/mfa/reset")
def reset_diretor_mfa(user_id: int, request: Request, db: Session = Depends(get_db), current_user: Usuario = Depends(admin_only)):
    """Revoga o MFA de um diretor travado fora da conta (ex: perdeu o celular).
    O diretor tera que recadastrar o TOTP no proximo login. Nao restaura nem
    exibe o segredo antigo."""
    diretor = db.query(Usuario).filter(Usuario.id == user_id, Usuario.perfil == PerfilEnum.diretor).first()
    if not diretor:
        raise HTTPException(status_code=404, detail="Diretor nao encontrado")
    diretor.mfa_enabled = False
    diretor.mfa_secret_enc = None
    diretor.mfa_pending_secret_enc = None
    diretor.mfa_pending_created_at = None
    db.query(MFABackupCode).filter(MFABackupCode.usuario_id == diretor.id).delete(synchronize_session=False)
    invalidate_user_sessions(db, diretor)
    db.add(Auditoria(
        escola_id=diretor.escola_id,
        usuario_id=current_user.id,
        acao="admin_reset_mfa_diretor",
        dados_novos={"diretor_id": diretor.id},
        ip=getattr(getattr(request, "client", None), "host", None),
    ))
    db.commit()
    return {"ok": True}


@router.post("/usuarios")
def create_usuario(body: AdminUsuarioCreate, db: Session = Depends(get_db), current_user: Usuario = Depends(admin_only)):
    data = body.model_dump()
    email = (data.get("email") or "").strip().lower()
    nome = (data.get("nome") or "").strip()
    senha = data.get("senha") or ""
    perfil_val = data.get("perfil", "coordenador")

    if perfil_val == "admin":
        raise HTTPException(403, "Admin e um login de desenvolvimento e nao pode ser criado pelo painel")
    if perfil_val not in {p.value for p in VISIBLE_USER_PERFIS}:
        raise HTTPException(400, "Perfil invalido")
    if not nome or not email or not senha:
        raise HTTPException(400, "Nome, e-mail e senha sao obrigatorios")
    if not validate_nome_seguro(nome):
        raise HTTPException(400, "Nome deve conter apenas letras.")
    if not validate_email_formato(email):
        raise HTTPException(400, "E-mail invalido.")
    if not validate_email_domain(email):
        raise HTTPException(400, "E-mail deve terminar com @escola.pr.gov.br")
    if not validate_senha_forte(senha):
        raise HTTPException(400, "Senha deve ter no minimo 8 caracteres e nao pode ser obvia")
    if not validate_senha_caracteres(senha):
        raise HTTPException(400, "Senha contem caracteres invalidos (use letras, numeros ou simbolos comuns).")
    if db.query(Usuario).filter(Usuario.email == email).first():
        raise HTTPException(400, "E-mail ja cadastrado")

    escola_id = data.get("escola_id")
    if escola_id and not db.query(Escola).filter(Escola.id == escola_id).first():
        raise HTTPException(404, "Escola nao encontrada")
    _tipo_limite = {"aluno": "alunos", "professor": "professores", "responsavel": "responsaveis"}.get(perfil_val)
    if _tipo_limite:
        check_limite_plano(db, escola_id, _tipo_limite)
    turma_id = data.get("turma_id")
    if turma_id:
        turma = db.query(Turma).filter(Turma.id == turma_id, Turma.ativo == True).first()
        if not turma or turma.escola_id != escola_id:
            raise HTTPException(403, "Turma nao pertence a escola informada")

    user = Usuario(
        nome=nome,
        email=email,
        senha_hash=hash_password(senha),
        perfil=perfil_val,
        escola_id=escola_id,
        telefone=data.get("telefone"),
    )
    db.add(user)
    db.flush()

    if perfil_val in ("coordenador", "diretor"):
        prefix = "DIR" if perfil_val == "diretor" else "COORD"
        registro = data.get("registro") or f"{prefix}{user.id:04d}"
        db.add(Coordenador(usuario_id=user.id, registro=registro))
    elif perfil_val == "professor":
        registro = data.get("registro") or f"PROF{user.id:04d}"
        db.add(Professor(usuario_id=user.id, registro=registro))
    elif perfil_val == "aluno":
        from routers.auth import _generate_unique_responsavel_code
        matricula = data.get("matricula") or f"USR{user.id:06d}"
        db.add(Aluno(
            usuario_id=user.id,
            matricula=matricula,
            codigo_responsavel=_generate_unique_responsavel_code(db),
            turma_id=turma_id,
        ))
    elif perfil_val == "responsavel":
        db.add(Responsavel(usuario_id=user.id))

    _log(db, current_user, "create", "usuarios", user.id, {"email": user.email, "perfil": perfil_val})
    db.commit()
    db.refresh(user)
    return {"id": user.id, "nome": user.nome, "email": user.email, "perfil": user.perfil.value, "escola_id": user.escola_id}


@router.put("/usuarios/{user_id}/toggle")
def toggle_usuario(user_id: int, db: Session = Depends(get_db), current_user: Usuario = Depends(admin_only)):
    user = db.query(Usuario).filter(Usuario.id == user_id).first()
    if not user:
        raise HTTPException(404, "Usuario nao encontrado")
    if user.perfil == PerfilEnum.admin:
        raise HTTPException(403, "Admin nao pode ser gerenciado por esta tela")
    user.ativo = not user.ativo
    invalidate_user_sessions(db, user)
    _log(db, current_user, "update", "usuarios", user.id, {"ativo": user.ativo})
    _log_user_active_change(db, current_user, user, "admin_global.toggle_usuario")
    db.commit()
    return {"ativo": user.ativo}


@router.put("/usuarios/{user_id}/senha")
def reset_senha(user_id: int, body: ResetSenhaRequest, db: Session = Depends(get_db), current_user: Usuario = Depends(admin_only)):
    user = db.query(Usuario).filter(Usuario.id == user_id).first()
    if not user:
        raise HTTPException(404, "Usuario nao encontrado")
    if user.perfil == PerfilEnum.admin:
        raise HTTPException(403, "Admin nao pode ser gerenciado por esta tela")
    nova = body.senha or ""
    if not validate_senha_forte(nova):
        raise HTTPException(400, "Senha deve ter no minimo 8 caracteres e nao pode ser obvia")
    if not validate_senha_caracteres(nova):
        raise HTTPException(400, "Senha contem caracteres invalidos (use letras, numeros ou simbolos comuns).")
    user.senha_hash = hash_password(nova)
    invalidate_user_sessions(db, user)
    _log(db, current_user, "update", "usuarios", user.id, {"senha": "reset"})
    db.commit()
    return {"message": "Senha redefinida com sucesso"}


@router.put("/usuarios/{user_id}/escola")
def atribuir_escola(user_id: int, body: AtribuirEscolaRequest, db: Session = Depends(get_db), current_user: Usuario = Depends(admin_only)):
    user = db.query(Usuario).filter(Usuario.id == user_id).first()
    if not user:
        raise HTTPException(404, "Usuario nao encontrado")
    if user.perfil == PerfilEnum.admin:
        raise HTTPException(403, "Admin nao pode ser vinculado a escola")
    escola_id = body.escola_id
    if escola_id and not db.query(Escola).filter(Escola.id == escola_id).first():
        raise HTTPException(404, "Escola nao encontrada")
    changed = user.escola_id != escola_id
    user.escola_id = escola_id
    if changed:
        invalidate_user_sessions(db, user)
    _log(db, current_user, "update", "usuarios", user.id, {"escola_id": escola_id})
    db.commit()
    return {"message": "Escola atribuida"}


@router.get("/planos")
def list_planos(db: Session = Depends(get_db), _=Depends(admin_only)):
    _seed_planos_if_empty(db)
    planos = db.query(PlanoSistema).order_by(PlanoSistema.valor_mensal, PlanoSistema.nome).all()
    return [_plano_out(p) for p in planos]


@router.post("/planos")
def create_plano(body: dict, db: Session = Depends(get_db), current_user: Usuario = Depends(admin_only)):
    payload = _clean_plano_payload(body)
    if db.query(PlanoSistema).filter(PlanoSistema.nome == payload["nome"]).first():
        raise HTTPException(400, "Ja existe um plano com este nome")
    plano = PlanoSistema(**payload)
    db.add(plano)
    db.flush()
    _log(db, current_user, "create", "planos_sistema", plano.id, payload)
    db.commit()
    db.refresh(plano)
    return _plano_out(plano)


@router.put("/planos/{plano_id}")
def update_plano(plano_id: int, body: dict, db: Session = Depends(get_db), current_user: Usuario = Depends(admin_only)):
    plano = db.query(PlanoSistema).filter(PlanoSistema.id == plano_id).first()
    if not plano:
        raise HTTPException(404, "Plano nao encontrado")
    payload = _clean_plano_payload(body, partial=True)
    if "nome" in payload:
        existing = db.query(PlanoSistema).filter(PlanoSistema.nome == payload["nome"], PlanoSistema.id != plano_id).first()
        if existing:
            raise HTTPException(400, "Ja existe outro plano com este nome")
    for key, value in payload.items():
        setattr(plano, key, value)
    _log(db, current_user, "update", "planos_sistema", plano.id, payload)
    db.commit()
    db.refresh(plano)
    return _plano_out(plano)


@router.post("/planos/{plano_id}/duplicar")
def duplicate_plano(plano_id: int, db: Session = Depends(get_db), current_user: Usuario = Depends(admin_only)):
    plano = db.query(PlanoSistema).filter(PlanoSistema.id == plano_id).first()
    if not plano:
        raise HTTPException(404, "Plano nao encontrado")
    base = f"{plano.nome} Copia"
    nome = base
    n = 2
    while db.query(PlanoSistema).filter(PlanoSistema.nome == nome).first():
        nome = f"{base} {n}"
        n += 1
    novo = PlanoSistema(
        nome=nome,
        descricao=plano.descricao,
        valor_mensal=plano.valor_mensal,
        valor_anual=plano.valor_anual,
        limite_alunos=plano.limite_alunos,
        limite_professores=plano.limite_professores,
        limite_responsaveis=plano.limite_responsaveis,
        limite_armazenamento_mb=plano.limite_armazenamento_mb,
        recursos=list(plano.recursos or []),
        links_sociais=dict(plano.links_sociais or {}),
        link_personalizado=dict(plano.link_personalizado or {}),
        posicoes_links=list(plano.posicoes_links or []),
        ativo=False,
    )
    db.add(novo)
    db.flush()
    _log(db, current_user, "duplicate", "planos_sistema", novo.id, {"origem": plano.id})
    db.commit()
    db.refresh(novo)
    return _plano_out(novo)


@router.put("/planos/{plano_id}/toggle")
def toggle_plano(plano_id: int, db: Session = Depends(get_db), current_user: Usuario = Depends(admin_only)):
    plano = db.query(PlanoSistema).filter(PlanoSistema.id == plano_id).first()
    if not plano:
        raise HTTPException(404, "Plano nao encontrado")
    plano.ativo = not plano.ativo
    _log(db, current_user, "toggle", "planos_sistema", plano.id, {"ativo": plano.ativo})
    db.commit()
    return {"ativo": plano.ativo}


@router.delete("/planos/{plano_id}")
def delete_plano(plano_id: int, db: Session = Depends(get_db), current_user: Usuario = Depends(admin_only)):
    plano = db.query(PlanoSistema).filter(PlanoSistema.id == plano_id).first()
    if not plano:
        raise HTTPException(404, "Plano nao encontrado")
    escolas_usando = db.query(Escola).filter(Escola.plano == plano.nome).count()
    vinculos_adicionais = db.query(EscolaPlano).filter(EscolaPlano.plano_id == plano_id).count()
    if escolas_usando or vinculos_adicionais:
        raise HTTPException(400, "Nao e possivel excluir: existem escolas usando este plano (como principal ou adicional)")
    _log(db, current_user, "delete", "planos_sistema", plano.id, {"nome": plano.nome})
    db.delete(plano)
    db.commit()
    return {"message": "Plano excluido"}


@router.get("/auditoria")
def get_auditoria_global(
    escola_id: Optional[int] = None,
    acao: Optional[str] = None,
    perfil: Optional[str] = None,
    usuario_id: Optional[int] = None,
    nome: Optional[str] = None,
    limit: int = 100,
    db: Session = Depends(get_db),
    _=Depends(admin_only),
):
    query = (
        db.query(Auditoria)
        .join(Usuario, Auditoria.usuario_id == Usuario.id)
        .filter(Usuario.perfil.in_(AUDIT_VISIBLE_PERFIS))
        .order_by(Auditoria.created_at.desc())
    )
    if escola_id:
        query = query.filter(Usuario.escola_id == escola_id)
    if acao:
        query = query.filter(Auditoria.acao == acao)
    if perfil:
        query = query.filter(Usuario.perfil == perfil)
    if usuario_id:
        query = query.filter(Auditoria.usuario_id == usuario_id)
    if nome:
        query = query.filter(Usuario.nome.ilike(f"%{nome.strip()}%"))

    logs = query.limit(min(limit, 500)).all()
    result = []
    for log in logs:
        user = log.usuario
        result.append({
            "id": log.id,
            "usuario_id": log.usuario_id,
            "usuario_nome": user.nome if user else None,
            "usuario_perfil": user.perfil.value if user else None,
            "escola_id": user.escola_id if user else None,
            "escola_nome": user.escola.nome if user and user.escola else None,
            "acao": log.acao,
            "tabela_afetada": log.tabela_afetada,
            "ip": log.ip,
            "created_at": log.created_at,
        })
    return result


VERSAO_PADRAO = "2.0.0"


def _versao_atual(db: Session) -> str:
    ultima = db.query(AtualizacaoSistema).order_by(AtualizacaoSistema.created_at.desc()).first()
    return ultima.versao if ultima else VERSAO_PADRAO


@router.get("/versao-atual")
def get_versao_atual(db: Session = Depends(get_db), _=Depends(get_current_user)):
    return {"versao": _versao_atual(db)}


@router.get("/sistema")
def get_sistema(db: Session = Depends(get_db), _=Depends(admin_only)):
    import platform

    parsed_db_url = urlparse(DATABASE_URL)
    db_engine = parsed_db_url.scheme.split("+", 1)[0] or "desconhecido"
    db_name = parsed_db_url.path.lstrip("/") or "desconhecido"

    return {
        "versao": _versao_atual(db),
        "python": platform.python_version(),
        "plataforma": platform.system(),
        "db_engine": db_engine,
        "db_name": db_name,
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "resumo": {
            "escolas_cadastradas": db.query(Escola).count(),
            "escolas_ativas": db.query(Escola).filter(Escola.ativo == True).count(),
            "diretores": db.query(Usuario).filter(Usuario.perfil == PerfilEnum.diretor, Usuario.escola_id.isnot(None)).count(),
            "coordenadores": db.query(Coordenador).count(),
            "alunos": db.query(Aluno).count(),
            "professores": db.query(Professor).count(),
            "usuarios_visiveis": db.query(Usuario).filter(Usuario.perfil.in_(VISIBLE_USER_PERFIS)).count(),
        },
        "tabelas": {
            "escolas": db.query(Escola).count(),
            "usuarios": db.query(Usuario).count(),
            "alunos": db.query(Aluno).count(),
            "professores": db.query(Professor).count(),
            "coordenadores": db.query(Coordenador).count(),
            "turmas": db.query(Turma).count(),
            "notas": db.query(Nota).count(),
            "frequencias": db.query(Frequencia).count(),
            "chat_msgs": db.query(ChatMensagem).count(),
            "livros": db.query(Livro).count(),
            "emprestimos": db.query(Emprestimo).count(),
            "laboratorios": db.query(Laboratorio).count(),
            "cronograma_aulas": db.query(CronogramaAula).count(),
            "notificacoes": db.query(Notificacao).count(),
            "auditoria": db.query(Auditoria).count(),
        },
    }




@router.post("/comunicacao")
def enviar_comunicacao_global(body: dict, db: Session = Depends(get_db), current_user: Usuario = Depends(admin_only)):
    titulo = (body.get("titulo") or "").strip()
    conteudo = (body.get("conteudo") or "").strip()
    destino = body.get("destino") or "Todas as escolas"
    canal = body.get("canal") or "Interno"
    if not titulo or not conteudo:
        raise HTTPException(400, "Titulo e conteudo sao obrigatorios")

    escolas_query = db.query(Escola)
    if str(destino).isdigit():
        escolas_query = escolas_query.filter(Escola.id == int(destino))
    escolas = escolas_query.all()

    criados = 0
    notificacoes = 0
    for escola in escolas:
        comunicado = None
        if canal.lower() == "interno":
            comunicado = Comunicado(
                escola_id=escola.id,
                titulo=titulo,
                conteudo=conteudo,
                autor_id=current_user.id,
                segmento="geral",
                fixado=False,
            )
            db.add(comunicado)
            db.flush()
            criados += 1
        usuarios = db.query(Usuario).filter(Usuario.escola_id == escola.id, Usuario.perfil.in_(VISIBLE_USER_PERFIS)).all()
        for usuario in usuarios:
            criar_notificacao(
                db,
                usuario_id=usuario.id, titulo=titulo, mensagem=conteudo, tipo="comunicado_global",
                link="#comunicados", comunicado_id=comunicado.id if comunicado else None,
            )
            notificacoes += 1

    _log(db, current_user, "publish", "comunicacao_global", None, {"titulo": titulo, "destino": destino, "canal": canal, "escolas": len(escolas)})
    db.commit()
    return {"message": "Comunicacao enviada", "escolas": len(escolas), "comunicados": criados, "notificacoes": notificacoes, "canal": canal}


@router.get("/atualizacoes")
def listar_atualizacoes(db: Session = Depends(get_db), current_user: Usuario = Depends(require_perfil("admin", "diretor", "coordenador"))):
    items = db.query(AtualizacaoSistema).order_by(AtualizacaoSistema.created_at.desc()).all()
    return {
        "items": [
            {
                "id": item.id,
                "versao": item.versao,
                "titulo": item.titulo,
                "descricao": item.descricao,
                "data_implementacao": item.data_implementacao,
                "created_at": item.created_at,
            }
            for item in items
        ]
    }


@router.post("/atualizacoes")
def publicar_atualizacao(body: dict, db: Session = Depends(get_db), current_user: Usuario = Depends(admin_only)):
    titulo = (body.get("titulo") or "").strip()
    descricao = (body.get("descricao") or "").strip()
    versao = (body.get("versao") or "").strip()
    data_implementacao = (body.get("data_implementacao") or "").strip()
    if not titulo or not descricao or not versao or not data_implementacao:
        raise HTTPException(400, "Versao, titulo, descricao e data de implementacao sao obrigatorios")
    if db.query(AtualizacaoSistema).filter(AtualizacaoSistema.versao == versao).first():
        raise HTTPException(400, "Ja existe uma atualizacao com esta versao")

    item = AtualizacaoSistema(
        versao=versao,
        titulo=titulo,
        descricao=descricao,
        data_implementacao=data_implementacao,
        created_by=current_user.id,
    )
    db.add(item)
    db.flush()
    usuarios = db.query(Usuario).filter(Usuario.perfil.in_([PerfilEnum.diretor, PerfilEnum.coordenador])).all()
    for usuario in usuarios:
        criar_notificacao(
            db, usuario_id=usuario.id, titulo=f"Atualizacao ATLAS: {titulo}", mensagem=descricao,
            tipo="atualizacao", link="#caixa-entrada",
        )
    _log(db, current_user, "publish", "atualizacoes_sistema", item.id, {"versao": versao, "titulo": titulo})
    db.commit()
    return {
        "id": item.id,
        "versao": item.versao,
        "titulo": item.titulo,
        "descricao": item.descricao,
        "data_implementacao": item.data_implementacao,
        "created_at": item.created_at,
    }


@router.delete("/atualizacoes/{update_id}")
def excluir_atualizacao(update_id: int, db: Session = Depends(get_db), current_user: Usuario = Depends(admin_only)):
    item = db.query(AtualizacaoSistema).filter(AtualizacaoSistema.id == update_id).first()
    if not item:
        raise HTTPException(404, "Atualizacao nao encontrada")
    db.delete(item)
    _log(db, current_user, "delete", "atualizacoes_sistema", update_id, {})
    db.commit()
    return {"message": "Atualizacao excluida"}


def _gerar_backup_arquivo():
    """Gera o arquivo de backup local (SQLite ou pg_dump). Retorna (nome, destino)."""
    from pathlib import Path
    import shutil
    import subprocess

    backups_dir = Path(__file__).resolve().parents[2] / "backups"
    backups_dir.mkdir(exist_ok=True)
    timestamp = datetime.utcnow().strftime('%Y%m%d-%H%M%S')

    if DATABASE_URL.startswith("sqlite:///"):
        db_path = Path(DATABASE_URL.replace("sqlite:///", ""))
        if not db_path.is_absolute():
            db_path = Path(__file__).resolve().parents[2] / db_path
        if not db_path.exists():
            raise HTTPException(404, "Arquivo do banco SQLite nao encontrado para backup")
        nome = f"atlas-backup-{timestamp}.db"
        destino = backups_dir / nome
        shutil.copy2(db_path, destino)
    else:
        pg_dump = shutil.which("pg_dump")
        if not pg_dump:
            raise HTTPException(
                status_code=501,
                detail=(
                    "pg_dump nao esta instalado no ambiente. Use backups nativos do Supabase "
                    "ou instale pg_dump/rode backup agendado fora do Render."
                ),
            )
        nome = f"atlas-backup-{timestamp}.dump"
        destino = backups_dir / nome
        # Nao passar a URL (com a senha) no argv: ela ficaria visivel em `ps`/tabela
        # de processos do host. As credenciais vao por variaveis de ambiente PG*.
        import os
        parsed_db = urlparse(DATABASE_URL)
        env = os.environ.copy()
        if parsed_db.password:
            env["PGPASSWORD"] = parsed_db.password
        if parsed_db.username:
            env["PGUSER"] = parsed_db.username
        if parsed_db.hostname:
            env["PGHOST"] = parsed_db.hostname
        if parsed_db.port:
            env["PGPORT"] = str(parsed_db.port)
        dbname = (parsed_db.path or "").lstrip("/") or ""
        result = subprocess.run(
            [pg_dump, "--format=custom", "--no-owner", "--no-privileges", "--dbname", dbname, "--file", str(destino)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=120,
            env=env,
        )
        if result.returncode != 0:
            destino.unlink(missing_ok=True)
            raise HTTPException(500, "Falha ao gerar backup PostgreSQL com pg_dump")

    return nome, destino


def _gerar_backup_com_drive():
    """Gera o backup local e, se configurado, envia uma copia para o Google Drive.

    Falhas no upload do Drive nao derrubam o backup local: ficam reportadas
    em "drive_erro" na resposta.
    """
    from services import gdrive_backup

    nome, destino = _gerar_backup_arquivo()
    resposta = {
        "filename": nome,
        "size_bytes": destino.stat().st_size,
        "created_at": datetime.utcnow().isoformat() + "Z",
        "download_url": f"/api/admin-global/backups/download/{nome}",
        "drive": None,
        "drive_erro": None,
    }
    if gdrive_backup.is_configured():
        upload_path, upload_nome, tmp_encrypted = destino, nome, None
        try:
            if settings.BACKUP_ENCRYPTION_KEY:
                from cryptography.fernet import Fernet
                import base64
                from hashlib import sha256
                key = base64.urlsafe_b64encode(sha256(settings.BACKUP_ENCRYPTION_KEY.encode()).digest())
                tmp_encrypted = destino.with_name(destino.name + ".enc")
                tmp_encrypted.write_bytes(Fernet(key).encrypt(destino.read_bytes()))
                upload_path, upload_nome = tmp_encrypted, nome + ".enc"
            resposta["drive"] = gdrive_backup.upload_backup(upload_path, upload_nome)
            resposta["drive_encrypted"] = bool(settings.BACKUP_ENCRYPTION_KEY)
        except Exception as exc:
            logger.exception("Falha ao enviar backup para o Google Drive")
            resposta["drive_erro"] = str(exc)
        finally:
            if tmp_encrypted is not None:
                tmp_encrypted.unlink(missing_ok=True)
    return resposta


@router.post("/backups/manual")
def gerar_backup_manual(current_user: Usuario = Depends(admin_only)):
    """Gera backup real quando possível e envia uma copia ao Google Drive (se configurado).

    SQLite: copia o arquivo .db.
    PostgreSQL/Supabase: tenta usar pg_dump se disponível no ambiente.
    Em produção séria, mantenha também backup nativo/agendado do Supabase.
    """
    return _gerar_backup_com_drive()


@router.post("/backups/auto")
def gerar_backup_automatico(request: Request):
    """Endpoint para disparo automatico do backup por um agendador externo
    (cron job, GitHub Actions, cron-job.org, etc). Protegido por segredo
    compartilhado (header X-Backup-Secret), nao por login de admin - o
    agendador nao tem sessao de usuario.
    """
    segredo = settings.BACKUP_CRON_SECRET
    if not segredo:
        raise HTTPException(501, "BACKUP_CRON_SECRET nao configurado neste ambiente.")
    # Comparacao em tempo constante para nao vazar o segredo por timing.
    enviado = request.headers.get("x-backup-secret") or ""
    if not compare_digest(enviado, segredo):
        raise HTTPException(403, "Segredo invalido")
    return _gerar_backup_com_drive()


@router.get("/backups")
def listar_backups(_=Depends(admin_only)):
    from pathlib import Path
    backups_dir = Path(__file__).resolve().parents[2] / "backups"
    backups_dir.mkdir(exist_ok=True)
    items = []
    arquivos = list(backups_dir.glob("*.db")) + list(backups_dir.glob("*.dump")) + list(backups_dir.glob("*.sql"))
    for f in sorted(arquivos, key=lambda x: x.stat().st_mtime, reverse=True):
        items.append({
            "filename": f.name,
            "size_bytes": f.stat().st_size,
            "created_at": datetime.fromtimestamp(f.stat().st_mtime).isoformat(),
        })
    from services import gdrive_backup
    return {
        "items": items,
        "drive_configurado": gdrive_backup.is_configured(),
        "automatico": (
            "Backup automatico no Google Drive configurado. Um agendador externo pode chamar "
            "POST /api/admin-global/backups/auto com o header X-Backup-Secret."
            if settings.BACKUP_CRON_SECRET
            else "Configure GOOGLE_DRIVE_SERVICE_ACCOUNT_JSON, GOOGLE_DRIVE_BACKUP_FOLDER_ID e "
                 "BACKUP_CRON_SECRET para habilitar o backup automatico no Google Drive."
        ),
    }


@router.get("/backups/download/{filename}")
def baixar_backup(filename: str, _=Depends(admin_only)):
    from pathlib import Path
    if "/" in filename or "\\" in filename or ".." in filename:
        raise HTTPException(400, "Nome invalido")
    if not filename.endswith((".db", ".dump", ".sql")):
        raise HTTPException(400, "Extensao invalida")
    path = (Path(__file__).resolve().parents[2] / "backups" / filename).resolve()
    backups_root = (Path(__file__).resolve().parents[2] / "backups").resolve()
    if backups_root not in path.parents or not path.exists():
        raise HTTPException(404, "Backup nao encontrado")
    return FileResponse(str(path), filename=filename, media_type="application/octet-stream")

