import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from sqlalchemy.orm import Session
from typing import List, Optional
from database import get_db
from models.models import Auditoria, Livro, Emprestimo, Aluno, Turma, Usuario
from schemas.schemas import LivroCreate, LivroOut, EmprestimoCreate, EmprestimoOut
from services import storage
from utils.security import block_support_mode, get_current_user, normalizar_escola_id_usuario, require_perfil, _log_acesso_negado

router = APIRouter(tags=["Biblioteca"])

# Limite de emprestimos ativos que um aluno pode se auto-registrar sem
# intervencao de coordenador/diretor. Sem isso, o autoatendimento (que nao
# passa por aprovacao de operador) permitia um aluno esvaziar o acervo
# sozinho, um pedido a pedido.
MAX_EMPRESTIMOS_ATIVOS_AUTOATENDIMENTO = 5

_CAPA_ALLOWED_EXT = {"png", "jpg", "jpeg", "webp"}
_CAPA_ALLOWED_MIME = {"image/png", "image/jpeg", "image/webp"}
_CAPA_MAX_SIZE = 5 * 1024 * 1024


def _eid(current_user: Usuario) -> Optional[int]:
    if current_user.perfil.value == "admin":
        raise HTTPException(403, "Acesso negado para este perfil")
    escola_id = normalizar_escola_id_usuario(current_user)
    if not escola_id:
        raise HTTPException(403, "Usuario sem escola vinculada")
    return escola_id


def _check_livro_escola(livro: Livro, current_user: Usuario, request: Request, db: Session):
    eid = _eid(current_user)
    if livro.escola_id != eid:
        _log_acesso_negado(db, current_user, "acesso_negado_escola", request)
        raise HTTPException(403, "Acesso negado")


def _ensure_turma_da_escola(db: Session, turma_id: Optional[int], escola_id: int) -> None:
    if not turma_id:
        return
    turma = db.query(Turma).filter(Turma.id == turma_id, Turma.escola_id == escola_id).first()
    if not turma:
        raise HTTPException(404, "Turma nao encontrada nesta escola")


async def _validar_capa(capa: UploadFile) -> bytes:
    ext = capa.filename.rsplit(".", 1)[-1].lower() if capa.filename and "." in capa.filename else ""
    if ext not in _CAPA_ALLOWED_EXT:
        raise HTTPException(400, f"Extensao de capa nao permitida. Use: {', '.join(sorted(_CAPA_ALLOWED_EXT))}")
    if (capa.content_type or "").lower() not in _CAPA_ALLOWED_MIME:
        raise HTTPException(400, f"Tipo de arquivo nao permitido para capa: {capa.content_type}")
    content = await capa.read()
    if len(content) > _CAPA_MAX_SIZE:
        raise HTTPException(400, "Capa muito grande. Limite: 5 MB")
    if ext in {"jpg", "jpeg"} and not content.startswith(b"\xff\xd8\xff"):
        raise HTTPException(400, "Imagem JPEG invalida")
    if ext == "png" and not content.startswith(b"\x89PNG\r\n\x1a\n"):
        raise HTTPException(400, "Imagem PNG invalida")
    if ext == "webp" and not (content.startswith(b"RIFF") and content[8:12] == b"WEBP"):
        raise HTTPException(400, "Imagem WEBP invalida")
    return content


@router.get("/livros", response_model=List[LivroOut])
def list_livros(
    busca: Optional[str] = None,
    categoria: Optional[str] = None,
    disponivel: Optional[bool] = None,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    q = db.query(Livro)
    eid = _eid(current_user)
    if eid is not None:
        q = q.filter(Livro.escola_id == eid)
    perfil = current_user.perfil.value
    if perfil == "aluno":
        turma_id = current_user.aluno.turma_id if current_user.aluno else None
        q = q.filter((Livro.turma_id == turma_id) | (Livro.turma_id == None))
    elif perfil == "responsavel":
        aluno = current_user.responsavel.aluno if current_user.responsavel else None
        turma_id = aluno.turma_id if aluno else None
        q = q.filter((Livro.turma_id == turma_id) | (Livro.turma_id == None))
    if busca:
        q = q.filter(
            (Livro.titulo.ilike(f"%{busca}%")) | (Livro.autor.ilike(f"%{busca}%"))
        )
    if categoria:
        q = q.filter(Livro.categoria == categoria)
    if disponivel is not None:
        q = q.filter(Livro.quantidade_disponivel > 0) if disponivel else q.filter(Livro.quantidade_disponivel == 0)
    return q.all()


@router.post("/livros", response_model=LivroOut)
async def create_livro(
    titulo: str = Form(...),
    descricao: str = Form(""),
    autor: str = Form(""),
    categoria: str = Form(None),
    editora: str = Form(None),
    isbn: str = Form(None),
    ano_publicacao: int = Form(None),
    quantidade_total: int = Form(1),
    turma_id: int = Form(None),
    capa: UploadFile = File(None),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("coordenador", "diretor")),
    _: Usuario = Depends(block_support_mode),
):
    titulo = (titulo or "").strip()
    if not titulo:
        raise HTTPException(400, "Informe o titulo do livro.")
    if quantidade_total < 1:
        raise HTTPException(400, "Quantidade deve ser pelo menos 1.")
    eid = _eid(current_user)
    _ensure_turma_da_escola(db, turma_id, eid)

    capa_url = None
    if capa and capa.filename:
        content = await _validar_capa(capa)
        ext = capa.filename.rsplit(".", 1)[-1].lower()
        fname = f"{uuid.uuid4()}.{ext}"
        storage.save_bytes("biblioteca", fname, content)
        capa_url = f"/uploads/biblioteca/{fname}"

    livro = Livro(
        titulo=titulo,
        descricao=(descricao or "").strip() or None,
        autor=(autor or "").strip(),
        categoria=categoria,
        editora=editora,
        isbn=isbn,
        ano_publicacao=ano_publicacao,
        quantidade_total=quantidade_total,
        quantidade_disponivel=quantidade_total,
        turma_id=turma_id,
        capa_url=capa_url,
        escola_id=eid,
    )
    db.add(livro)
    db.commit()
    db.refresh(livro)
    return livro


@router.put("/livros/{livro_id}", response_model=LivroOut)
def update_livro(
    livro_id: int,
    body: LivroCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("coordenador", "diretor")),
    _: Usuario = Depends(block_support_mode),
):
    livro = db.query(Livro).filter(Livro.id == livro_id).first()
    if not livro:
        raise HTTPException(404, "Livro não encontrado")
    _check_livro_escola(livro, current_user, request, db)
    eid = _eid(current_user)
    _ensure_turma_da_escola(db, body.turma_id, eid)
    for k, v in body.model_dump().items():
        setattr(livro, k, v)
    db.commit()
    db.refresh(livro)
    return livro


@router.delete("/livros/{livro_id}")
def delete_livro(
    livro_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("coordenador", "diretor")),
    _: Usuario = Depends(block_support_mode),
):
    livro = db.query(Livro).filter(Livro.id == livro_id).first()
    if not livro:
        raise HTTPException(404, "Livro não encontrado")
    _check_livro_escola(livro, current_user, request, db)
    db.delete(livro)
    db.commit()
    return {"message": "Livro removido"}


@router.get("/emprestimos", response_model=List[EmprestimoOut])
def list_emprestimos(
    aluno_id: Optional[int] = None,
    status: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    q = db.query(Emprestimo)
    if current_user.perfil.value == "aluno" and current_user.aluno:
        q = q.filter(Emprestimo.aluno_id == current_user.aluno.id)
    elif current_user.perfil.value == "responsavel":
        if not current_user.responsavel or not current_user.responsavel.aluno_id:
            raise HTTPException(403, "Responsavel sem aluno vinculado")
        aluno = current_user.responsavel.aluno
        if not aluno or not aluno.usuario or not aluno.usuario.escola_id:
            raise HTTPException(403, "Responsavel sem aluno/escola vinculada")
        q = q.filter(Emprestimo.aluno_id == current_user.responsavel.aluno_id)
    else:
        if current_user.perfil.value not in {"coordenador", "diretor"}:
            raise HTTPException(403, "Acesso negado para este perfil")
        eid = _eid(current_user)
        if eid is not None:
            # Filtra empréstimos onde o aluno pertence à escola
            q = q.join(Emprestimo.aluno).join(Aluno.usuario).filter(Usuario.escola_id == eid)
        if aluno_id:
            q = q.filter(Emprestimo.aluno_id == aluno_id)
    if status:
        q = q.filter(Emprestimo.status == status)
    return q.order_by(Emprestimo.created_at.desc()).all()


@router.post("/emprestimos", response_model=EmprestimoOut)
def create_emprestimo(
    body: EmprestimoCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
    _: Usuario = Depends(block_support_mode),
):
    if current_user.perfil.value not in ("coordenador", "diretor", "aluno"):
        raise HTTPException(403, "Perfil sem permissao para emprestar livros")

    aluno_id = body.aluno_id
    autoatendimento = current_user.perfil.value == "aluno"
    if autoatendimento:
        if not current_user.aluno:
            raise HTTPException(400, "Aluno nao vinculado ao usuario")
        aluno_id = current_user.aluno.id
        ativos = db.query(Emprestimo).filter(
            Emprestimo.aluno_id == aluno_id,
            Emprestimo.status == "ativo",
        ).count()
        if ativos >= MAX_EMPRESTIMOS_ATIVOS_AUTOATENDIMENTO:
            raise HTTPException(
                409,
                f"Limite de {MAX_EMPRESTIMOS_ATIVOS_AUTOATENDIMENTO} emprestimos ativos por autoatendimento atingido. "
                "Procure a coordenacao/direcao para novos emprestimos.",
            )
    elif not aluno_id:
        raise HTTPException(400, "Informe o aluno para registrar o emprestimo")

    # Valida que o aluno pertence à mesma escola
    aluno = db.query(Aluno).filter(Aluno.id == aluno_id).first()
    if not aluno:
        raise HTTPException(404, "Aluno nao encontrado")
    eid = _eid(current_user)
    if not aluno.usuario or aluno.usuario.escola_id != eid:
        _log_acesso_negado(db, current_user, "acesso_negado_escola", request)
        raise HTTPException(403, "Aluno de outra escola")

    # with_for_update() trava a linha do livro ate o commit, serializando
    # emprestimos concorrentes do mesmo exemplar (mesmo padrao usado em
    # laboratorios.py) -- sem isso, duas requisicoes simultaneas podiam
    # passar pelo check de quantidade_disponivel antes da primeira commitar.
    livro = db.query(Livro).filter(Livro.id == body.livro_id).with_for_update().first()
    if not livro:
        raise HTTPException(404, "Livro não encontrado")
    if livro.escola_id != eid:
        _log_acesso_negado(db, current_user, "acesso_negado_escola", request)
        raise HTTPException(403, "Livro de outra escola")
    if livro.quantidade_disponivel < 1:
        raise HTTPException(400, "Livro não disponível")
    emp = Emprestimo(
        livro_id=body.livro_id,
        aluno_id=aluno_id,
        data_emprestimo=body.data_emprestimo,
        data_devolucao_prevista=body.data_devolucao_prevista,
    )
    livro.quantidade_disponivel -= 1
    db.add(emp)
    if autoatendimento:
        db.add(Auditoria(
            escola_id=eid,
            usuario_id=current_user.id,
            acao="emprestimo_autoatendimento",
            tabela_afetada="emprestimos",
            dados_novos={"livro_id": livro.id, "aluno_id": aluno_id},
        ))
    db.commit()
    db.refresh(emp)
    return emp


@router.put("/emprestimos/{emp_id}/devolver")
def devolver(
    emp_id: int,
    data_real: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("coordenador", "diretor")),
    _: Usuario = Depends(block_support_mode),
):
    emp = db.query(Emprestimo).filter(Emprestimo.id == emp_id).first()
    if not emp:
        raise HTTPException(404, "Empréstimo não encontrado")
    eid = _eid(current_user)
    if not emp.aluno or not emp.aluno.usuario or emp.aluno.usuario.escola_id != eid:
        _log_acesso_negado(db, current_user, "acesso_negado_escola", request)
        raise HTTPException(403, "Acesso negado")
    livro = db.query(Livro).filter(Livro.id == emp.livro_id).with_for_update().first()
    emp.status = "devolvido"
    emp.data_devolucao_real = data_real
    livro.quantidade_disponivel += 1
    db.commit()
    return {"message": "Devolução registrada"}
