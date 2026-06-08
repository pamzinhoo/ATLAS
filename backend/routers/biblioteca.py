from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List, Optional
from database import get_db
from models.models import Livro, Emprestimo, Aluno, Usuario
from schemas.schemas import LivroCreate, LivroOut, EmprestimoCreate, EmprestimoOut
from utils.security import get_current_user, require_perfil

router = APIRouter(tags=["Biblioteca"])


@router.get("/livros", response_model=List[LivroOut])
def list_livros(
    busca: Optional[str] = None,
    categoria: Optional[str] = None,
    disponivel: Optional[bool] = None,
    db: Session = Depends(get_db),
    _=Depends(get_current_user),
):
    q = db.query(Livro)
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
    _=Depends(require_perfil("admin", "coordenador")),
):
    livro = Livro(**body.model_dump(), quantidade_disponivel=body.quantidade_total)
    db.add(livro)
    db.commit()
    db.refresh(livro)
    return livro


@router.put("/livros/{livro_id}", response_model=LivroOut)
def update_livro(
    livro_id: int,
    body: LivroCreate,
    db: Session = Depends(get_db),
    _=Depends(require_perfil("admin", "coordenador")),
):
    livro = db.query(Livro).filter(Livro.id == livro_id).first()
    if not livro:
        raise HTTPException(404, "Livro não encontrado")
    for k, v in body.model_dump().items():
        setattr(livro, k, v)
    db.commit()
    db.refresh(livro)
    return livro


@router.delete("/livros/{livro_id}")
def delete_livro(
    livro_id: int,
    db: Session = Depends(get_db),
    _=Depends(require_perfil("admin")),
):
    livro = db.query(Livro).filter(Livro.id == livro_id).first()
    if not livro:
        raise HTTPException(404, "Livro não encontrado")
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
    elif aluno_id:
        q = q.filter(Emprestimo.aluno_id == aluno_id)
    if status:
        q = q.filter(Emprestimo.status == status)
    return q.order_by(Emprestimo.created_at.desc()).all()


@router.post("/emprestimos", response_model=EmprestimoOut)
def create_emprestimo(
    body: EmprestimoCreate,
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

    livro = db.query(Livro).filter(Livro.id == body.livro_id).first()
    if not livro:
        raise HTTPException(404, "Livro não encontrado")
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
    db: Session = Depends(get_db),
    _=Depends(require_perfil("admin", "coordenador")),
):
    emp = db.query(Emprestimo).filter(Emprestimo.id == emp_id).first()
    if not emp:
        raise HTTPException(404, "Empréstimo não encontrado")
    emp.status = "devolvido"
    emp.data_devolucao_real = data_real
    emp.livro.quantidade_disponivel += 1
    db.commit()
    return {"message": "Devolução registrada"}
