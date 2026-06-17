from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from typing import List, Optional
from database import get_db
from models.models import Livro, Emprestimo, Aluno, Usuario
from schemas.schemas import LivroCreate, LivroOut, EmprestimoCreate, EmprestimoOut
from utils.security import get_current_user, require_perfil, _log_acesso_negado

router = APIRouter(tags=["Biblioteca"])


def _eid(current_user: Usuario) -> Optional[int]:
    if current_user.perfil.value == "admin":
        return None
    if not current_user.escola_id:
        raise HTTPException(403, "Usuario sem escola vinculada")
    return current_user.escola_id


def _check_livro_escola(livro: Livro, current_user: Usuario, request: Request, db: Session):
    eid = _eid(current_user)
    if eid is not None and livro.escola_id != eid:
        _log_acesso_negado(db, current_user, "acesso_negado_escola", request)
        raise HTTPException(403, "Acesso negado")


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
def create_livro(
    body: LivroCreate,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("admin", "coordenador")),
):
    eid = _eid(current_user)
    livro = Livro(
        **body.model_dump(),
        quantidade_disponivel=body.quantidade_total,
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
    current_user: Usuario = Depends(require_perfil("admin", "coordenador")),
):
    livro = db.query(Livro).filter(Livro.id == livro_id).first()
    if not livro:
        raise HTTPException(404, "Livro não encontrado")
    _check_livro_escola(livro, current_user, request, db)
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
    current_user: Usuario = Depends(require_perfil("admin")),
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
    else:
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
):
    if current_user.perfil.value not in ("admin", "coordenador", "aluno"):
        raise HTTPException(403, "Perfil sem permissao para emprestar livros")

    aluno_id = body.aluno_id
    if current_user.perfil.value == "aluno":
        if not current_user.aluno:
            raise HTTPException(400, "Aluno nao vinculado ao usuario")
        aluno_id = current_user.aluno.id
    elif not aluno_id:
        raise HTTPException(400, "Informe o aluno para registrar o emprestimo")

    # Valida que o aluno pertence à mesma escola
    aluno = db.query(Aluno).filter(Aluno.id == aluno_id).first()
    if not aluno:
        raise HTTPException(404, "Aluno nao encontrado")
    eid = _eid(current_user)
    if eid is not None and (not aluno.usuario or aluno.usuario.escola_id != eid):
        _log_acesso_negado(db, current_user, "acesso_negado_escola", request)
        raise HTTPException(403, "Aluno de outra escola")

    livro = db.query(Livro).filter(Livro.id == body.livro_id).first()
    if not livro:
        raise HTTPException(404, "Livro não encontrado")
    if eid is not None and livro.escola_id != eid:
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
    db.commit()
    db.refresh(emp)
    return emp


@router.put("/emprestimos/{emp_id}/devolver")
def devolver(
    emp_id: int,
    data_real: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("admin", "coordenador")),
):
    emp = db.query(Emprestimo).filter(Emprestimo.id == emp_id).first()
    if not emp:
        raise HTTPException(404, "Empréstimo não encontrado")
    eid = _eid(current_user)
    if eid is not None and emp.aluno and emp.aluno.usuario and emp.aluno.usuario.escola_id != eid:
        _log_acesso_negado(db, current_user, "acesso_negado_escola", request)
        raise HTTPException(403, "Acesso negado")
    emp.status = "devolvido"
    emp.data_devolucao_real = data_real
    emp.livro.quantidade_disponivel += 1
    db.commit()
    return {"message": "Devolução registrada"}
