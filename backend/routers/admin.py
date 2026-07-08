import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session
from typing import List, Optional
from database import get_db
from models.models import Usuario, Aluno, Professor, Turma, Disciplina, Coordenador, Responsavel, Auditoria, Escola
from schemas.schemas import (
    AlunoCreate, AlunoOut, ProfessorCreate, ProfessorOut,
    TurmaCreate, TurmaOut, DisciplinaCreate, DisciplinaOut,
    UsuarioOut, UsuarioUpdate, ProfissionalEscolaCreate
)
from utils.security import (
    block_support_mode,
    get_current_user,
    require_perfil,
    require_coord_features,
    require_director_features,
    hash_password,
    validate_email_domain,
    validate_nome_seguro,
    validate_email_formato,
    validate_senha_caracteres,
    validate_senha_forte,
    invalidate_user_sessions,
)
from utils.planos import check_limite_plano

router = APIRouter(tags=["Admin"])
logger = logging.getLogger("atlas.admin")


class AlunoUpdateRestrito(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nome: Optional[str] = None
    email: Optional[str] = None
    telefone: Optional[str] = None
    foto_url: Optional[str] = None
    matricula: Optional[str] = None
    turma_id: Optional[int] = None
    data_nascimento: Optional[str] = None
    cpf: Optional[str] = None
    endereco: Optional[str] = None

# admin = perfil global, reservado para rotas globais explicitas
# diretor/coordenador = perfis escolares filtrados por escola_id
dev_admin   = require_perfil("admin")
escola_admin = require_perfil("diretor")
academic_view = require_perfil("coordenador", "diretor")
professor_view = require_perfil("professor", "coordenador", "diretor")
school_manager = require_coord_features
director_manager = require_director_features


def _professor_turma_ids(db: Session, current_user: Usuario) -> Optional[set]:
    """None = sem restricao (coordenador/diretor). Um set (possivelmente vazio)
    para professor, com as turmas onde ele tem disciplina ativa."""
    if current_user.perfil.value != "professor":
        return None
    if not current_user.professor:
        return set()
    return {
        d.turma_id for d in db.query(Disciplina).filter(
            Disciplina.professor_id == current_user.professor.id,
            Disciplina.ativo == True,
        ).all()
    }


def _eid(u) -> Optional[int]:
    """Retorna escola_id do usuario para filtrar queries escolares."""
    if not u.escola_id:
        raise HTTPException(403, "Usuario sem escola vinculada")
    return u.escola_id


def _require_school_id(current_user: Usuario, requested_school_id: Optional[int] = None) -> int:
    if not current_user.escola_id:
        raise HTTPException(403, "Diretor sem escola vinculada")
    return current_user.escola_id


def _ensure_turma_escola(db: Session, turma_id: Optional[int], escola_id: int) -> None:
    if not turma_id:
        return
    turma = db.query(Turma).filter(Turma.id == turma_id, Turma.ativo == True).first()
    if not turma or turma.escola_id != escola_id:
        raise HTTPException(403, "Turma nao pertence a sua escola")


def _ensure_professor_escola(db: Session, professor_id: Optional[int], escola_id: int) -> None:
    if not professor_id:
        return
    prof = db.query(Professor).filter(Professor.id == professor_id).first()
    if not prof or not prof.usuario or prof.usuario.escola_id != escola_id:
        raise HTTPException(403, "Professor nao pertence a sua escola")


def _audit_user_active_change(
    db: Session,
    current_user: Usuario,
    target_user: Usuario,
    ativo: bool,
    origem: str,
    motivo: Optional[str] = None,
) -> None:
    db.add(Auditoria(
        escola_id=getattr(current_user, "escola_id", None),
        usuario_id=current_user.id,
        acao="usuario_ativado" if ativo else "usuario_desativado",
        tabela_afetada="usuarios",
        registro_id=target_user.id,
        dados_novos={
            "usuario_afetado_id": target_user.id,
            "ativo": ativo,
            "origem": origem,
            "motivo": motivo or ("reativacao_administrativa" if ativo else "desativacao_administrativa"),
        },
    ))
    logger.info(
        "usuario_active_changed origem=%s actor_id=%s target_user_id=%s ativo=%s motivo=%s",
        origem,
        current_user.id,
        target_user.id,
        ativo,
        motivo or "",
    )


def _mask_codigo_responsavel(codigo: Optional[str]) -> Optional[str]:
    if not codigo:
        return None
    codigo = str(codigo)
    return f"RESP-**-{codigo[-4:]}" if len(codigo) >= 4 else "RESP-**"


def _create_school_professional(
    db: Session,
    current_user: Usuario,
    body: ProfissionalEscolaCreate,
):
    data = body.model_dump() if hasattr(body, "model_dump") else body
    nome = (data.get("nome") or "").strip()
    email = (data.get("email") or "").strip().lower()
    senha = data.get("senha") or ""
    perfil = (data.get("perfil") or "coordenador").strip().lower()

    if perfil not in {"coordenador", "professor"}:
        raise HTTPException(400, "Perfil invalido para esta operacao")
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

    escola_id = _require_school_id(current_user, data.get("escola_id"))
    escola = db.query(Escola).filter(Escola.id == escola_id, Escola.ativo == True).first()
    if not escola:
        raise HTTPException(404, "Escola nao encontrada")
    if perfil == "professor":
        check_limite_plano(db, escola_id, "professores")

    user = Usuario(
        nome=nome,
        email=email,
        senha_hash=hash_password(senha),
        perfil=perfil,
        telefone=(data.get("telefone") or None),
        escola_id=escola_id,
    )
    db.add(user)
    db.flush()

    if perfil == "coordenador":
        registro = (data.get("registro") or f"COORD{user.id:04d}").strip()
        db.add(Coordenador(usuario_id=user.id, registro=registro))
    else:
        registro = (data.get("registro") or f"PROF{user.id:04d}").strip()
        formacao = (data.get("formacao") or None)
        db.add(Professor(usuario_id=user.id, registro=registro, formacao=formacao))

    db.add(Auditoria(
        escola_id=escola_id,
        usuario_id=current_user.id,
        acao=f"create_{perfil}",
        tabela_afetada="usuarios",
        registro_id=user.id,
        dados_novos={"email": email, "perfil": perfil, "escola_id": escola_id},
    ))
    db.commit()
    db.refresh(user)
    return {
        "id": user.id,
        "nome": user.nome,
        "email": user.email,
        "perfil": user.perfil.value,
        "ativo": user.ativo,
        "escola_id": user.escola_id,
        "created_at": user.created_at,
    }


# ── Métricas ──────────────────────────────────────────────────────────────────
@router.get("/metricas")
def get_metricas(db: Session = Depends(get_db), current_user=Depends(escola_admin)):
    from models.models import Nota, Frequencia
    eid = _eid(current_user)

    q_alunos = db.query(Aluno)
    q_profs  = db.query(Professor)
    q_turmas = db.query(Turma).filter(Turma.ativo == True)
    q_users  = db.query(Usuario)
    q_freq   = db.query(Frequencia)

    if eid is not None:
        q_alunos = q_alunos.join(Usuario, Usuario.id == Aluno.usuario_id).filter(Usuario.escola_id == eid)
        q_profs  = q_profs.join(Usuario, Usuario.id == Professor.usuario_id).filter(Usuario.escola_id == eid)
        q_turmas = q_turmas.filter(Turma.escola_id == eid)
        q_users  = q_users.filter(Usuario.escola_id == eid)
        q_freq   = q_freq.join(Aluno, Aluno.id == Frequencia.aluno_id).join(Usuario, Usuario.id == Aluno.usuario_id).filter(Usuario.escola_id == eid)

    freq_records = q_freq.all()
    freq_pct = 0.0
    if freq_records:
        presentes = sum(1 for f in freq_records if f.presente)
        freq_pct = round(presentes / len(freq_records) * 100, 1)

    return {
        "total_alunos": q_alunos.count(),
        "total_professores": q_profs.count(),
        "total_turmas": q_turmas.count(),
        "total_usuarios": q_users.count(),
        "frequencia_media": freq_pct,
    }


# ── Alunos ────────────────────────────────────────────────────────────────────
@router.get("/alunos", response_model=List[AlunoOut])
def list_alunos(db: Session = Depends(get_db), current_user=Depends(academic_view)):
    eid = _eid(current_user)
    q = db.query(Aluno)
    if eid is not None:
        q = q.join(Usuario, Usuario.id == Aluno.usuario_id).filter(Usuario.escola_id == eid)
    return q.all()


@router.post("/alunos", response_model=AlunoOut)
def create_aluno(body: AlunoCreate, db: Session = Depends(get_db), current_user=Depends(escola_admin), _: Usuario = Depends(block_support_mode)):
    eid = _eid(current_user)
    _ensure_turma_escola(db, body.turma_id, eid)
    check_limite_plano(db, eid, "alunos")
    if not validate_nome_seguro(body.nome):
        raise HTTPException(400, "Nome deve conter apenas letras.")
    if not validate_email_formato(body.email):
        raise HTTPException(400, "E-mail invalido.")
    if not validate_email_domain(body.email):
        raise HTTPException(400, "Domínio de e-mail não permitido")
    if not validate_senha_forte(body.senha or ""):
        raise HTTPException(400, "Senha deve ter no minimo 8 caracteres e nao pode ser obvia")
    if not validate_senha_caracteres(body.senha):
        raise HTTPException(400, "Senha contem caracteres invalidos (use letras, numeros ou simbolos comuns).")
    if db.query(Usuario).filter(Usuario.email == body.email).first():
        raise HTTPException(400, "E-mail já cadastrado")
    user = Usuario(
        nome=body.nome, email=body.email,
        senha_hash=hash_password(body.senha),
        perfil="aluno", telefone=body.telefone,
        escola_id=eid,
    )
    db.add(user)
    db.flush()
    from routers.auth import _generate_unique_responsavel_code
    aluno = Aluno(
        usuario_id=user.id, matricula=body.matricula, turma_id=body.turma_id,
        codigo_responsavel=_generate_unique_responsavel_code(db),
        data_nascimento=body.data_nascimento, cpf=body.cpf, endereco=body.endereco,
    )
    db.add(aluno)
    db.commit()
    db.refresh(aluno)
    return aluno


@router.put("/alunos/{aluno_id}")
def update_aluno(aluno_id: int, body: AlunoUpdateRestrito, db: Session = Depends(get_db), current_user=Depends(escola_admin), _: Usuario = Depends(block_support_mode)):
    aluno = db.query(Aluno).filter(Aluno.id == aluno_id).first()
    if not aluno:
        raise HTTPException(404, "Aluno não encontrado")
    eid = _eid(current_user)
    if eid is not None and aluno.usuario and aluno.usuario.escola_id != eid:
        raise HTTPException(403, "Acesso negado")
    dados = body.model_dump(exclude_unset=True)
    aluno_fields = {"matricula", "turma_id", "data_nascimento", "cpf", "endereco"}
    usuario_fields = {"nome", "email", "telefone", "foto_url"}

    if "nome" in dados and not validate_nome_seguro(dados["nome"]):
        raise HTTPException(400, "Nome deve conter apenas letras.")

    if "email" in dados:
        email = (dados["email"] or "").strip().lower()
        if not validate_email_formato(email):
            raise HTTPException(400, "E-mail invalido.")
        if not validate_email_domain(email):
            raise HTTPException(400, "Dominio de e-mail nao permitido")
        existing = db.query(Usuario).filter(Usuario.email == email, Usuario.id != aluno.usuario_id).first()
        if existing:
            raise HTTPException(400, "E-mail ja cadastrado")
        dados["email"] = email
    if "turma_id" in dados:
        _ensure_turma_escola(db, dados["turma_id"], eid)

    for campo in aluno_fields:
        if campo in dados:
            setattr(aluno, campo, dados[campo])
    for campo in usuario_fields:
        if campo in dados and aluno.usuario:
            setattr(aluno.usuario, campo, dados[campo])
    db.commit()
    return {"message": "Atualizado"}


@router.delete("/alunos/{aluno_id}")
def delete_aluno(aluno_id: int, db: Session = Depends(get_db), current_user=Depends(escola_admin), _: Usuario = Depends(block_support_mode)):
    aluno = db.query(Aluno).filter(Aluno.id == aluno_id).first()
    if not aluno:
        raise HTTPException(404, "Aluno não encontrado")
    eid = _eid(current_user)
    if eid is not None and aluno.usuario and aluno.usuario.escola_id != eid:
        raise HTTPException(403, "Acesso negado")
    aluno.usuario.ativo = False
    invalidate_user_sessions(db, aluno.usuario)
    _audit_user_active_change(db, current_user, aluno.usuario, False, "admin.delete_aluno", "aluno_desativado_por_diretor")
    db.commit()
    return {"message": "Aluno desativado"}


@router.get("/responsaveis-vinculados")
def list_responsaveis_vinculados(db: Session = Depends(get_db), current_user: Usuario = Depends(require_perfil("coordenador", "diretor"))):
    eid = _eid(current_user)
    responsaveis = (
        db.query(Responsavel)
        .join(Usuario, Responsavel.usuario_id == Usuario.id)
        .order_by(Usuario.nome)
        .all()
    )
    return [
        {
            "responsavel_id": r.id,
            "responsavel_nome": r.usuario.nome if r.usuario else "-",
            "responsavel_email": r.usuario.email if r.usuario else "-",
            "aluno_id": r.aluno_id,
            "aluno_nome": r.aluno.usuario.nome if r.aluno and r.aluno.usuario else None,
            "aluno_matricula": r.aluno.matricula if r.aluno else None,
            "codigo_responsavel": _mask_codigo_responsavel(r.aluno.codigo_responsavel) if r.aluno else None,
        }
        for r in responsaveis
        if r.usuario and r.usuario.ativo
        and (
            eid is None
            or (r.aluno and r.aluno.usuario and r.aluno.usuario.escola_id == eid)
        )
    ]


# ── Professores ───────────────────────────────────────────────────────────────
@router.get("/professores", response_model=List[ProfessorOut])
def list_professores(db: Session = Depends(get_db), current_user=Depends(require_perfil("coordenador", "diretor"))):
    eid = _eid(current_user)
    q = db.query(Professor)
    if eid is not None:
        q = q.join(Usuario, Usuario.id == Professor.usuario_id).filter(Usuario.escola_id == eid)
    return q.all()


@router.post("/professores", response_model=ProfessorOut)
def create_professor(body: ProfessorCreate, db: Session = Depends(get_db), current_user=Depends(escola_admin), _: Usuario = Depends(block_support_mode)):
    eid = _eid(current_user)
    check_limite_plano(db, eid, "professores")
    if not validate_nome_seguro(body.nome):
        raise HTTPException(400, "Nome deve conter apenas letras.")
    if not validate_email_formato(body.email):
        raise HTTPException(400, "E-mail invalido.")
    if not validate_email_domain(body.email):
        raise HTTPException(400, "Domínio de e-mail não permitido")
    if not validate_senha_forte(body.senha or ""):
        raise HTTPException(400, "Senha deve ter no minimo 8 caracteres e nao pode ser obvia")
    if not validate_senha_caracteres(body.senha):
        raise HTTPException(400, "Senha contem caracteres invalidos (use letras, numeros ou simbolos comuns).")
    if db.query(Usuario).filter(Usuario.email == body.email).first():
        raise HTTPException(400, "E-mail já cadastrado")
    user = Usuario(
        nome=body.nome, email=body.email,
        senha_hash=hash_password(body.senha),
        perfil="professor", telefone=body.telefone,
        escola_id=eid,
    )
    db.add(user)
    db.flush()
    prof = Professor(usuario_id=user.id, registro=body.registro, formacao=body.formacao)
    db.add(prof)
    db.commit()
    db.refresh(prof)
    return prof


@router.delete("/professores/{prof_id}")
def delete_professor(prof_id: int, db: Session = Depends(get_db), current_user=Depends(escola_admin), _: Usuario = Depends(block_support_mode)):
    # Aceita usuario_id (retornado por list_profissionais) ou Professor.id
    prof = db.query(Professor).filter(Professor.usuario_id == prof_id).first()
    if not prof:
        prof = db.query(Professor).filter(Professor.id == prof_id).first()
    if not prof:
        raise HTTPException(404, "Professor não encontrado")
    eid = _eid(current_user)
    if eid is not None and prof.usuario and prof.usuario.escola_id != eid:
        raise HTTPException(403, "Acesso negado")
    prof.usuario.ativo = False
    invalidate_user_sessions(db, prof.usuario)
    _audit_user_active_change(db, current_user, prof.usuario, False, "admin.delete_professor", "professor_desativado_por_diretor")
    db.commit()
    return {"message": "Professor desativado"}


# ── Turmas ────────────────────────────────────────────────────────────────────
@router.get("/turmas", response_model=List[TurmaOut])
def list_turmas(db: Session = Depends(get_db), current_user=Depends(academic_view)):
    eid = _eid(current_user)
    q = db.query(Turma).filter(Turma.ativo == True)
    if eid is not None:
        q = q.filter(Turma.escola_id == eid)
    return q.all()


@router.post("/turmas", response_model=TurmaOut)
def create_turma(body: TurmaCreate, db: Session = Depends(get_db), current_user=Depends(director_manager), _: Usuario = Depends(block_support_mode)):
    turma = Turma(**body.model_dump(), escola_id=_eid(current_user))
    db.add(turma)
    db.commit()
    db.refresh(turma)
    return turma


@router.put("/turmas/{turma_id}", response_model=TurmaOut)
def update_turma(turma_id: int, body: TurmaCreate, db: Session = Depends(get_db), current_user=Depends(director_manager), _: Usuario = Depends(block_support_mode)):
    eid = _eid(current_user)
    q = db.query(Turma).filter(Turma.id == turma_id)
    if eid is not None:
        q = q.filter(Turma.escola_id == eid)
    turma = q.first()
    if not turma:
        raise HTTPException(404, "Turma não encontrada")
    for k, v in body.model_dump().items():
        setattr(turma, k, v)
    db.commit()
    db.refresh(turma)
    return turma


@router.delete("/turmas/{turma_id}")
def delete_turma(turma_id: int, db: Session = Depends(get_db), current_user=Depends(director_manager), _: Usuario = Depends(block_support_mode)):
    eid = _eid(current_user)
    q = db.query(Turma).filter(Turma.id == turma_id)
    if eid is not None:
        q = q.filter(Turma.escola_id == eid)
    turma = q.first()
    if not turma:
        raise HTTPException(404, "Turma não encontrada")
    turma.ativo = False
    db.commit()
    return {"message": "Turma desativada"}


# ── Minhas turmas/disciplinas/alunos (professor + coordenador/diretor) ────────
# Mesmas rotas de admin/turmas, admin/disciplinas e admin/alunos, mas
# acessiveis tambem a professores, restritas as turmas onde eles lecionam.
@router.get("/minhas-turmas", response_model=List[TurmaOut])
def list_minhas_turmas(db: Session = Depends(get_db), current_user=Depends(professor_view)):
    eid = _eid(current_user)
    q = db.query(Turma).filter(Turma.ativo == True, Turma.escola_id == eid)
    turma_ids = _professor_turma_ids(db, current_user)
    if turma_ids is not None:
        if not turma_ids:
            return []
        q = q.filter(Turma.id.in_(turma_ids))
    return q.all()


@router.get("/minhas-disciplinas", response_model=List[DisciplinaOut])
def list_minhas_disciplinas(turma_id: Optional[int] = None, db: Session = Depends(get_db), current_user=Depends(professor_view)):
    eid = _eid(current_user)
    q = db.query(Disciplina).filter(Disciplina.ativo == True).join(
        Turma, Turma.id == Disciplina.turma_id
    ).filter(Turma.escola_id == eid)
    if turma_id:
        q = q.filter(Disciplina.turma_id == turma_id)
    if current_user.perfil.value == "professor":
        if not current_user.professor:
            return []
        q = q.filter(Disciplina.professor_id == current_user.professor.id)
    return q.all()


@router.get("/minhas-turmas/{turma_id}/alunos", response_model=List[AlunoOut])
def list_alunos_da_turma(turma_id: int, db: Session = Depends(get_db), current_user=Depends(professor_view)):
    eid = _eid(current_user)
    turma = db.query(Turma).filter(Turma.id == turma_id, Turma.escola_id == eid).first()
    if not turma:
        raise HTTPException(404, "Turma não encontrada")
    if current_user.perfil.value == "professor":
        turma_ids = _professor_turma_ids(db, current_user)
        if turma_id not in turma_ids:
            raise HTTPException(403, "Professor não vinculado a esta turma")
    return db.query(Aluno).join(Usuario, Usuario.id == Aluno.usuario_id).filter(
        Aluno.turma_id == turma_id, Usuario.escola_id == eid
    ).all()


# ── Disciplinas ───────────────────────────────────────────────────────────────
@router.get("/disciplinas", response_model=List[DisciplinaOut])
def list_disciplinas(turma_id: Optional[int] = None, db: Session = Depends(get_db), current_user=Depends(academic_view)):
    eid = _eid(current_user)
    q = db.query(Disciplina).filter(Disciplina.ativo == True)
    if eid is not None:
        q = q.join(Turma, Turma.id == Disciplina.turma_id).filter(Turma.escola_id == eid)
    if turma_id:
        q = q.filter(Disciplina.turma_id == turma_id)
    return q.all()


@router.post("/disciplinas", response_model=DisciplinaOut)
def create_disciplina(body: DisciplinaCreate, db: Session = Depends(get_db), current_user=Depends(escola_admin), _: Usuario = Depends(block_support_mode)):
    eid = _eid(current_user)
    if eid is not None:
        turma = db.query(Turma).filter(Turma.id == body.turma_id, Turma.escola_id == eid).first()
        if not turma:
            raise HTTPException(403, "Turma não pertence à sua escola")
    _ensure_professor_escola(db, body.professor_id, eid)
    disc = Disciplina(**body.model_dump())
    db.add(disc)
    db.commit()
    db.refresh(disc)
    return disc


@router.delete("/disciplinas/{disc_id}")
def delete_disciplina(disc_id: int, db: Session = Depends(get_db), current_user=Depends(escola_admin), _: Usuario = Depends(block_support_mode)):
    disc = db.query(Disciplina).filter(Disciplina.id == disc_id).first()
    if not disc:
        raise HTTPException(404, "Disciplina não encontrada")
    eid = _eid(current_user)
    if eid is not None:
        turma = db.query(Turma).filter(Turma.id == disc.turma_id, Turma.escola_id == eid).first()
        if not turma:
            raise HTTPException(403, "Acesso negado")
    disc.ativo = False
    db.commit()
    return {"message": "Disciplina desativada"}


# ── Auditoria ─────────────────────────────────────────────────────────────────
@router.get("/auditoria")
def get_auditoria(limit: int = 100, db: Session = Depends(get_db), current_user=Depends(escola_admin)):
    eid = _eid(current_user)
    q = db.query(Auditoria).order_by(Auditoria.created_at.desc())
    if eid is not None:
        q = q.filter(Auditoria.escola_id == eid)
    logs = q.limit(limit).all()
    return [{"id": l.id, "usuario_id": l.usuario_id, "acao": l.acao,
             "tabela_afetada": l.tabela_afetada, "ip": l.ip,
             "created_at": l.created_at} for l in logs]


# ── Usuários ──────────────────────────────────────────────────────────────────
@router.get("/usuarios", response_model=List[UsuarioOut])
def list_usuarios(db: Session = Depends(get_db), current_user=Depends(escola_admin)):
    eid = _eid(current_user)
    q = db.query(Usuario)
    if eid is not None:
        q = q.filter(Usuario.escola_id == eid)
    return q.all()


@router.get("/profissionais")
def list_profissionais(
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(director_manager),
):
    escola_id = _require_school_id(current_user)
    usuarios = (
        db.query(Usuario)
        .filter(
            Usuario.escola_id == escola_id,
            Usuario.perfil.in_(["coordenador", "professor"]),
        )
        .order_by(Usuario.created_at.desc())
        .all()
    )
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


@router.post("/profissionais")
def create_profissional(
    body: ProfissionalEscolaCreate,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(director_manager),
    _: Usuario = Depends(block_support_mode),
):
    return _create_school_professional(db, current_user, body)


@router.put("/usuarios/{user_id}", response_model=UsuarioOut)
def update_usuario(user_id: int, body: UsuarioUpdate, db: Session = Depends(get_db), current_user=Depends(escola_admin), _: Usuario = Depends(block_support_mode)):
    eid = _eid(current_user)
    q = db.query(Usuario).filter(Usuario.id == user_id)
    if eid is not None:
        q = q.filter(Usuario.escola_id == eid)
    user = q.first()
    if not user:
        raise HTTPException(404, "Usuário não encontrado")
    dados = body.model_dump(exclude_none=True)
    old_ativo = user.ativo
    for k, v in dados.items():
        setattr(user, k, v)
    if "ativo" in dados and user.ativo != old_ativo:
        invalidate_user_sessions(db, user)
        _audit_user_active_change(db, current_user, user, bool(user.ativo), "admin.update_usuario")
    db.commit()
    db.refresh(user)
    return user
