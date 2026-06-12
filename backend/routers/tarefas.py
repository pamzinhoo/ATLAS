from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from typing import Optional
import aiofiles, os, uuid
from database import get_db
from models.models import Tarefa, EntregaTarefa, Aluno, Disciplina, Notificacao, Usuario
from utils.security import block_support_mode, get_current_user, require_perfil

router = APIRouter(tags=["Tarefas"])

UPLOAD_DIR = "uploads/tarefas"
os.makedirs(UPLOAD_DIR, exist_ok=True)

_ALLOWED_EXT  = {"pdf", "png", "jpg", "jpeg", "doc", "docx"}
_ALLOWED_MIME = {
    "application/pdf", "image/png", "image/jpeg",
    "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}
_MAX_SIZE = 10 * 1024 * 1024  # 10 MB


async def _validate_upload(arquivo: UploadFile) -> bytes:
    """V-07: valida extensão, MIME e tamanho do arquivo."""
    ext = (arquivo.filename.rsplit(".", 1)[-1].lower()) if "." in arquivo.filename else ""
    if ext not in _ALLOWED_EXT:
        raise HTTPException(400, f"Extensão não permitida. Use: {', '.join(_ALLOWED_EXT)}")
    if arquivo.content_type not in _ALLOWED_MIME:
        raise HTTPException(400, f"Tipo de arquivo não permitido: {arquivo.content_type}")
    content = await arquivo.read()
    if len(content) > _MAX_SIZE:
        raise HTTPException(400, "Arquivo muito grande. Limite: 10 MB")
    return content


@router.get("/")
def list_tarefas(
    turma_id: Optional[int] = None,
    disciplina_id: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    q = db.query(Tarefa).filter(Tarefa.ativo == True)
    if current_user.perfil.value == "aluno":
        if current_user.aluno and current_user.aluno.turma_id:
            q = q.filter(Tarefa.turma_id == current_user.aluno.turma_id)
        else:
            return []
    elif current_user.perfil.value == "responsavel":
        aluno = current_user.responsavel.aluno if current_user.responsavel else None
        if not aluno or not aluno.turma_id:
            return []
        q = q.filter(Tarefa.turma_id == aluno.turma_id)
    elif current_user.perfil.value == "professor":
        if not current_user.professor:
            return []
        disc_ids = [d.id for d in current_user.professor.disciplinas]
        q = q.filter(Tarefa.disciplina_id.in_(disc_ids))
    else:
        if turma_id:
            q = q.filter(Tarefa.turma_id == turma_id)
        if disciplina_id:
            q = q.filter(Tarefa.disciplina_id == disciplina_id)
    tarefas = q.order_by(Tarefa.created_at.desc()).all()
    result = []
    for t in tarefas:
        entry = {
            "id": t.id, "titulo": t.titulo, "descricao": t.descricao,
            "prazo": t.prazo, "arquivo_url": t.arquivo_url,
            "pontuacao_max": t.pontuacao_max,
            "disciplina": t.disciplina.nome if t.disciplina else None,
            "disciplina_id": t.disciplina_id,
            "turma_id": t.turma_id,
            "criado_por": t.criado_por,
            "created_at": str(t.created_at),
        }
        if current_user.perfil.value in ("aluno", "responsavel"):
            aluno_ref = current_user.aluno
            if current_user.perfil.value == "responsavel" and current_user.responsavel:
                aluno_ref = current_user.responsavel.aluno
            if not aluno_ref:
                entry["entrega"] = None
                result.append(entry)
                continue
            entrega = db.query(EntregaTarefa).filter(
                EntregaTarefa.tarefa_id == t.id,
                EntregaTarefa.aluno_id == aluno_ref.id,
            ).first()
            entry["entrega"] = {
                "id": entrega.id, "nota": entrega.nota,
                "corrigido": entrega.corrigido, "feedback": entrega.feedback,
                "data_entrega": str(entrega.data_entrega),
            } if entrega else None
        result.append(entry)
    return result


@router.post("/")
async def create_tarefa(
    titulo: str = Form(...),
    descricao: str = Form(None),
    disciplina_id: int = Form(...),
    turma_id: int = Form(None),
    prazo: str = Form(None),
    pontuacao_max: float = Form(10.0),
    arquivo: UploadFile = File(None),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("professor", "coordenador", "diretor", "admin")),
    _: Usuario = Depends(block_support_mode),
):
    arquivo_url = None
    if arquivo and arquivo.filename:
        content = await _validate_upload(arquivo)
        ext = arquivo.filename.rsplit(".", 1)[-1].lower()
        fname = f"{uuid.uuid4()}.{ext}"
        path = os.path.join(UPLOAD_DIR, fname)
        async with aiofiles.open(path, "wb") as f:
            await f.write(content)
        arquivo_url = f"/uploads/tarefas/{fname}"

    escola_id = current_user.escola_id
    tarefa = Tarefa(
        titulo=titulo, descricao=descricao, disciplina_id=disciplina_id,
        turma_id=turma_id, prazo=prazo, pontuacao_max=pontuacao_max,
        arquivo_url=arquivo_url, criado_por=current_user.id, escola_id=escola_id,
    )
    db.add(tarefa)
    db.flush()

    # Notifica alunos da turma
    if turma_id:
        alunos = db.query(Aluno).filter(Aluno.turma_id == turma_id).all()
        for aluno in alunos:
            db.add(Notificacao(
                usuario_id=aluno.usuario_id,
                titulo="Nova Tarefa",
                mensagem=f'A tarefa "{titulo}" foi publicada. Prazo: {prazo or "Sem prazo"}',
                tipo="tarefa",
            ))
    db.commit()
    db.refresh(tarefa)
    return {"id": tarefa.id, "titulo": tarefa.titulo, "created_at": str(tarefa.created_at)}


@router.delete("/{tarefa_id}")
def delete_tarefa(
    tarefa_id: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("professor", "coordenador", "diretor", "admin")),
    _: Usuario = Depends(block_support_mode),
):
    tarefa = db.query(Tarefa).filter(Tarefa.id == tarefa_id).first()
    if not tarefa:
        raise HTTPException(404, "Tarefa não encontrada")
    tarefa.ativo = False
    db.commit()
    return {"ok": True}


@router.get("/{tarefa_id}/entregas")
def list_entregas(
    tarefa_id: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("professor", "coordenador", "diretor", "admin")),
):
    entregas = db.query(EntregaTarefa).filter(EntregaTarefa.tarefa_id == tarefa_id).all()
    return [{
        "id": e.id, "aluno_id": e.aluno_id,
        "aluno_nome": e.aluno.usuario.nome if e.aluno and e.aluno.usuario else None,
        "conteudo": e.conteudo, "arquivo_url": e.arquivo_url,
        "nota": e.nota, "corrigido": e.corrigido, "feedback": e.feedback,
        "data_entrega": str(e.data_entrega),
    } for e in entregas]


@router.post("/{tarefa_id}/entregar")
async def entregar_tarefa(
    tarefa_id: int,
    conteudo: str = Form(None),
    arquivo: UploadFile = File(None),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("aluno")),
    _: Usuario = Depends(block_support_mode),
):
    if not current_user.aluno:
        raise HTTPException(403, "Perfil de aluno não encontrado")
    tarefa = db.query(Tarefa).filter(Tarefa.id == tarefa_id, Tarefa.ativo == True).first()
    if not tarefa:
        raise HTTPException(404, "Tarefa não encontrada")

    existing = db.query(EntregaTarefa).filter(
        EntregaTarefa.tarefa_id == tarefa_id,
        EntregaTarefa.aluno_id == current_user.aluno.id,
    ).first()
    if existing:
        raise HTTPException(400, "Você já entregou esta tarefa")

    arquivo_url = None
    if arquivo and arquivo.filename:
        content = await _validate_upload(arquivo)
        ext = arquivo.filename.rsplit(".", 1)[-1].lower()
        fname = f"{uuid.uuid4()}.{ext}"
        path = os.path.join(UPLOAD_DIR, fname)
        async with aiofiles.open(path, "wb") as f:
            await f.write(content)
        arquivo_url = f"/uploads/tarefas/{fname}"

    entrega = EntregaTarefa(
        tarefa_id=tarefa_id, aluno_id=current_user.aluno.id,
        conteudo=conteudo, arquivo_url=arquivo_url,
    )
    db.add(entrega)
    db.commit()
    db.refresh(entrega)
    return {"id": entrega.id, "data_entrega": str(entrega.data_entrega)}


@router.put("/{tarefa_id}/entregas/{entrega_id}/corrigir")
def corrigir_entrega(
    tarefa_id: int,
    entrega_id: int,
    nota: float,
    feedback: str = None,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("professor", "coordenador", "diretor", "admin")),
):
    entrega = db.query(EntregaTarefa).filter(
        EntregaTarefa.id == entrega_id,
        EntregaTarefa.tarefa_id == tarefa_id,
    ).first()
    if not entrega:
        raise HTTPException(404, "Entrega não encontrada")
    entrega.nota = nota
    entrega.feedback = feedback
    entrega.corrigido = True
    db.add(Notificacao(
        usuario_id=entrega.aluno.usuario_id,
        titulo="Tarefa Corrigida",
        mensagem=f"Sua tarefa foi corrigida. Nota: {nota}. {feedback or ''}",
        tipo="tarefa",
    ))
    db.commit()
    return {"ok": True, "nota": nota}
