from datetime import date
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from typing import Optional
import os, uuid
from database import get_db
from models.models import Tarefa, EntregaTarefa, Aluno, Disciplina, Notificacao, Turma, Usuario
from services import notas_service, realtime, storage
from services.notificacoes import criar_notificacao
from utils.security import block_support_mode, get_current_user, normalizar_escola_id_usuario, require_perfil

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
    if ext == "pdf" and not content.startswith(b"%PDF"):
        raise HTTPException(400, "PDF invalido")
    if ext in {"jpg", "jpeg"} and not content.startswith(b"\xff\xd8\xff"):
        raise HTTPException(400, "Imagem JPEG invalida")
    if ext == "png" and not content.startswith(b"\x89PNG\r\n\x1a\n"):
        raise HTTPException(400, "Imagem PNG invalida")
    if ext in {"doc", "docx"} and b"<script" in content[:4096].lower():
        raise HTTPException(400, "Documento invalido")
    return content



def _school_id(current_user: Usuario):
    escola_id = normalizar_escola_id_usuario(current_user)
    if not escola_id:
        raise HTTPException(403, "Usuario sem escola vinculada")
    return escola_id


def _ensure_disciplina_turma_access(db: Session, disciplina_id: int, turma_id: Optional[int], current_user: Usuario) -> Disciplina:
    disciplina = db.query(Disciplina).filter(Disciplina.id == disciplina_id, Disciplina.ativo == True).first()
    if not disciplina:
        raise HTTPException(404, "Disciplina nao encontrada")
    if turma_id and disciplina.turma_id and disciplina.turma_id != turma_id:
        raise HTTPException(403, "Disciplina nao pertence a turma informada")
    turma = disciplina.turma or (db.query(Turma).filter(Turma.id == turma_id).first() if turma_id else None)
    escola_id = turma.escola_id if turma else _school_id(current_user)
    if escola_id != _school_id(current_user):
        raise HTTPException(403, "Disciplina de outra escola")
    if current_user.perfil.value == "professor":
        if not current_user.professor or disciplina.professor_id != current_user.professor.id:
            raise HTTPException(403, "Professor nao vinculado a esta disciplina")
    return disciplina


def _ensure_tarefa_manage_access(db: Session, tarefa: Tarefa, current_user: Usuario):
    perfil = current_user.perfil.value
    if tarefa.escola_id != _school_id(current_user):
        raise HTTPException(403, "Acesso negado")
    if perfil in ("coordenador", "diretor"):
        return
    if perfil == "professor":
        if not current_user.professor:
            raise HTTPException(403, "Professor sem vinculo")
        if tarefa.criado_por == current_user.id:
            return
        disciplina = tarefa.disciplina
        if disciplina and disciplina.professor_id == current_user.professor.id:
            return
    raise HTTPException(403, "Acesso negado")


def _ensure_aluno_pode_entregar(tarefa: Tarefa, current_user: Usuario):
    if not current_user.aluno:
        raise HTTPException(403, "Perfil de aluno nao encontrado")
    escola_id = _school_id(current_user)
    if tarefa.escola_id != escola_id:
        raise HTTPException(403, "Tarefa de outra escola")
    if tarefa.turma_id and tarefa.turma_id != current_user.aluno.turma_id:
        raise HTTPException(403, "Tarefa de outra turma")



@router.get("/")
def list_tarefas(
    turma_id: Optional[int] = None,
    disciplina_id: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    q = db.query(Tarefa).filter(Tarefa.ativo == True)
    if current_user.perfil.value == "aluno":
        if not current_user.aluno or not current_user.aluno.turma_id:
            raise HTTPException(403, "Aluno sem turma vinculada")
        q = q.filter(
            Tarefa.escola_id == _school_id(current_user),
            Tarefa.turma_id == current_user.aluno.turma_id,
        )
    elif current_user.perfil.value == "responsavel":
        aluno = current_user.responsavel.aluno if current_user.responsavel else None
        if not aluno or not aluno.turma_id:
            raise HTTPException(403, "Responsavel sem aluno/turma vinculada")
        q = q.filter(
            Tarefa.escola_id == _school_id(current_user),
            Tarefa.turma_id == aluno.turma_id,
        )
    elif current_user.perfil.value == "professor":
        if not current_user.professor:
            return []
        disc_ids = [d.id for d in current_user.professor.disciplinas]
        q = q.filter(
            Tarefa.escola_id == _school_id(current_user),
            Tarefa.disciplina_id.in_(disc_ids),
        )
    else:
        eid = _school_id(current_user)
        if eid:
            q = q.filter(Tarefa.escola_id == eid)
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
            "bimestre": t.bimestre,
            "ano_letivo": t.ano_letivo,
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
    bimestre: int = Form(...),
    ano_letivo: int = Form(None),
    slot_nota: str = Form(None),
    arquivo: UploadFile = File(None),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("professor", "coordenador", "diretor")),
    _: Usuario = Depends(block_support_mode),
):
    if bimestre not in (1, 2, 3, 4):
        raise HTTPException(422, "Bimestre deve ser 1, 2, 3 ou 4")
    if slot_nota and slot_nota not in notas_service.SLOTS_VALIDOS:
        raise HTTPException(422, "slot_nota invalido")
    disciplina = _ensure_disciplina_turma_access(db, disciplina_id, turma_id, current_user)
    turma_id = turma_id or disciplina.turma_id
    ano_letivo = ano_letivo or date.today().year

    arquivo_url = None
    if arquivo and arquivo.filename:
        content = await _validate_upload(arquivo)
        ext = arquivo.filename.rsplit(".", 1)[-1].lower()
        fname = f"{uuid.uuid4()}.{ext}"
        storage.save_bytes("tarefas", fname, content)
        arquivo_url = f"/uploads/tarefas/{fname}"

    escola_id = _school_id(current_user)
    tarefa = Tarefa(
        titulo=titulo, descricao=descricao, disciplina_id=disciplina_id,
        turma_id=turma_id, prazo=prazo, pontuacao_max=pontuacao_max,
        bimestre=bimestre, ano_letivo=ano_letivo, slot_nota=slot_nota or None,
        arquivo_url=arquivo_url, criado_por=current_user.id, escola_id=escola_id,
    )
    db.add(tarefa)
    db.flush()

    # Notifica alunos da turma
    if turma_id:
        alunos = db.query(Aluno).filter(Aluno.turma_id == turma_id).all()
        for aluno in alunos:
            criar_notificacao(
                db,
                usuario_id=aluno.usuario_id,
                titulo="Nova Tarefa",
                mensagem=f'A tarefa "{titulo}" foi publicada. Prazo: {prazo or "Sem prazo"}',
                tipo="tarefa",
                link="#tarefas",
            )
    db.commit()
    db.refresh(tarefa)
    return {"id": tarefa.id, "titulo": tarefa.titulo, "created_at": str(tarefa.created_at)}


@router.delete("/{tarefa_id}")
def delete_tarefa(
    tarefa_id: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("professor", "coordenador", "diretor")),
    _: Usuario = Depends(block_support_mode),
):
    tarefa = db.query(Tarefa).filter(Tarefa.id == tarefa_id).first()
    if not tarefa:
        raise HTTPException(404, "Tarefa não encontrada")
    _ensure_tarefa_manage_access(db, tarefa, current_user)
    tarefa.ativo = False
    entrega_ids = [e.id for e in db.query(EntregaTarefa).filter(EntregaTarefa.tarefa_id == tarefa_id).all()]
    notas_service.remover_componentes_de_origem(db, origem="tarefa", origem_entrega_ids=entrega_ids)
    turma_id = tarefa.turma_id
    db.commit()
    if turma_id:
        for aluno in db.query(Aluno).filter(Aluno.turma_id == turma_id).all():
            realtime.push_to_user(aluno.usuario_id, {"type": "conteudo_removido", "rota": "tarefas"})
    return {"ok": True}


@router.get("/{tarefa_id}/entregas")
def list_entregas(
    tarefa_id: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("professor", "coordenador", "diretor")),
):
    tarefa = db.query(Tarefa).filter(Tarefa.id == tarefa_id, Tarefa.ativo == True).first()
    if not tarefa:
        raise HTTPException(404, "Tarefa não encontrada")
    _ensure_tarefa_manage_access(db, tarefa, current_user)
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
    _ensure_aluno_pode_entregar(tarefa, current_user)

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
        storage.save_bytes("tarefas", fname, content)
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
    current_user: Usuario = Depends(require_perfil("professor", "coordenador", "diretor")),
    _: Usuario = Depends(block_support_mode),
):
    entrega = db.query(EntregaTarefa).filter(
        EntregaTarefa.id == entrega_id,
        EntregaTarefa.tarefa_id == tarefa_id,
    ).first()
    if not entrega:
        raise HTTPException(404, "Entrega não encontrada")
    tarefa = db.query(Tarefa).filter(Tarefa.id == tarefa_id, Tarefa.ativo == True).first()
    if not tarefa:
        raise HTTPException(404, "Tarefa não encontrada")
    _ensure_tarefa_manage_access(db, tarefa, current_user)
    pontuacao_max = tarefa.pontuacao_max or 10.0
    if not (0 <= nota <= pontuacao_max):
        raise HTTPException(422, f"Nota deve estar entre 0 e {pontuacao_max}")
    entrega.nota = nota
    entrega.feedback = feedback
    entrega.corrigido = True
    criar_notificacao(
        db,
        usuario_id=entrega.aluno.usuario_id,
        titulo="Tarefa Corrigida",
        mensagem=f"Sua tarefa foi corrigida. Nota: {nota}. {feedback or ''}",
        tipo="tarefa",
        link="#tarefas",
    )
    if tarefa.bimestre and tarefa.ano_letivo:
        valor_normalizado = round((nota / pontuacao_max) * 10, 2) if pontuacao_max else nota
        if tarefa.slot_nota:
            notas_service.aplicar_nota_slot(
                db,
                aluno_id=entrega.aluno_id,
                disciplina_id=tarefa.disciplina_id,
                bimestre=tarefa.bimestre,
                ano_letivo=tarefa.ano_letivo,
                slot=tarefa.slot_nota,
                valor=valor_normalizado,
            )
        else:
            notas_service.upsert_componente(
                db,
                aluno_id=entrega.aluno_id,
                disciplina_id=tarefa.disciplina_id,
                bimestre=tarefa.bimestre,
                ano_letivo=tarefa.ano_letivo,
                origem="tarefa",
                origem_entrega_id=entrega.id,
                valor=valor_normalizado,
            )
    db.commit()
    return {"ok": True, "nota": nota}
