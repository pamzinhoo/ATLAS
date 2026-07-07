import os
import uuid
from datetime import date, datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from database import get_db
from models.models import (
    Aluno,
    Atividade,
    AtividadeEntrega,
    AtividadeEntregaArquivo,
    AtividadeTurma,
    Disciplina,
    Turma,
    Usuario,
)
from services import notas_service, realtime, storage
from utils.link_preview import fetch_link_preview
from utils.security import (
    block_support_mode,
    get_current_user,
    normalizar_escola_id_usuario,
    require_perfil,
)
from utils.uploads import (
    MAX_FILES_PER_ENTREGA,
    validar_upload_atividade,
)

router = APIRouter(tags=["Atividades"])

UPLOAD_DIR = "uploads/atividades"
os.makedirs(UPLOAD_DIR, exist_ok=True)

DESCRICAO_MAX_LEN = 30


def _school_id(current_user: Usuario) -> int:
    escola_id = normalizar_escola_id_usuario(current_user)
    if not escola_id:
        raise HTTPException(403, "Usuario sem escola vinculada")
    return escola_id


def _ensure_turma_para_atividade(db: Session, turma_id: int, escola_id: int, current_user: Usuario) -> Turma:
    """Mesma logica de `_ensure_turma_access` do mural.py: turma existe, e' da
    escola do usuario e, se professor, ele tem uma Disciplina ativa nessa turma."""
    turma = db.query(Turma).filter(Turma.id == turma_id).first()
    if not turma:
        raise HTTPException(403, f"Turma {turma_id} nao encontrada")
    if turma.escola_id != escola_id:
        raise HTTPException(403, f"Turma {turma_id} pertence a outra escola")
    if current_user.perfil.value == "professor":
        if not current_user.professor:
            raise HTTPException(403, "Professor sem vinculo")
        vinculo = db.query(Disciplina).filter(
            Disciplina.turma_id == turma_id,
            Disciplina.professor_id == current_user.professor.id,
            Disciplina.ativo == True,
        ).first()
        if not vinculo:
            raise HTTPException(403, f"Professor nao vinculado a turma {turma_id}")
    return turma


def _resolver_turmas_todas(db: Session, escola_id: int, current_user: Usuario) -> list[Turma]:
    perfil = current_user.perfil.value
    if perfil == "professor":
        if not current_user.professor:
            raise HTTPException(403, "Professor sem vinculo")
        # distinct() em Python (nao no SQL) porque "DISTINCT ON" e' sintaxe
        # especifica de Postgres; aqui o projeto roda em SQLite em dev.
        turma_ids = list({
            d.turma_id for d in db.query(Disciplina).filter(
                Disciplina.professor_id == current_user.professor.id,
                Disciplina.ativo == True,
            ).all()
        })
        if not turma_ids:
            return []
        return db.query(Turma).filter(Turma.id.in_(set(turma_ids)), Turma.escola_id == escola_id).all()
    # coordenador/diretor nao tem vinculo de disciplina (esse vinculo e' so de
    # professor<->turma via `disciplinas`), entao "todas as turmas" para eles
    # significa todas as turmas ativas da escola que administram.
    return db.query(Turma).filter(Turma.escola_id == escola_id, Turma.ativo == True).all()


def _atividade_to_dict(atividade: Atividade) -> dict:
    return {
        "id": atividade.id,
        "titulo": atividade.titulo,
        "descricao": atividade.descricao,
        "link": atividade.link,
        "link_preview_titulo": atividade.link_preview_titulo,
        "link_preview_icone_url": atividade.link_preview_icone_url,
        "autor_id": atividade.autor_id,
        "turma_ids": [t.turma_id for t in atividade.turmas],
        "disciplina_id": atividade.disciplina_id,
        "disciplina_nome": atividade.disciplina.nome if atividade.disciplina else None,
        "bimestre": atividade.bimestre,
        "ano_letivo": atividade.ano_letivo,
        "slot_nota": atividade.slot_nota,
        "created_at": str(atividade.created_at),
    }


def _arquivo_to_dict(arquivo: AtividadeEntregaArquivo) -> dict:
    return {
        "id": arquivo.id,
        "nome_original": arquivo.nome_original,
        "url": f"/uploads/atividades/{os.path.basename(arquivo.caminho_armazenado)}",
        "mime_type": arquivo.mime_type,
        "tamanho_bytes": arquivo.tamanho_bytes,
    }


def _entrega_to_dict(entrega: AtividadeEntrega) -> dict:
    return {
        "id": entrega.id,
        "aluno_id": entrega.aluno_id,
        "aluno_nome": entrega.aluno.usuario.nome if entrega.aluno and entrega.aluno.usuario else None,
        "status": entrega.status,
        "nota": entrega.nota,
        "entregue_em": str(entrega.entregue_em) if entrega.entregue_em else None,
        "avaliado_em": str(entrega.avaliado_em) if entrega.avaliado_em else None,
        "arquivos": [_arquivo_to_dict(a) for a in entrega.arquivos],
    }


@router.get("/minhas-turmas")
def list_minhas_turmas(
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("professor", "coordenador", "diretor")),
):
    """Turmas que o usuario logado pode escolher como destinatarias de uma
    atividade: mesma resolucao usada em "todas as turmas" na criacao."""
    escola_id = _school_id(current_user)
    turmas = _resolver_turmas_todas(db, escola_id, current_user)
    return [{"id": t.id, "nome": t.nome} for t in turmas]


@router.post("/")
async def create_atividade(
    titulo: str = Form(...),
    descricao: str = Form(...),
    link: Optional[str] = Form(None),
    turma_ids: Optional[str] = Form(None),  # CSV, ex: "1,2,3"
    todas_turmas: bool = Form(False),
    disciplina_id: Optional[int] = Form(None),
    bimestre: Optional[int] = Form(None),
    ano_letivo: Optional[int] = Form(None),
    slot_nota: Optional[str] = Form(None),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("professor", "coordenador", "diretor")),
    _: Usuario = Depends(block_support_mode),
):
    if len(descricao) > DESCRICAO_MAX_LEN:
        raise HTTPException(422, f"Descricao deve ter no maximo {DESCRICAO_MAX_LEN} caracteres")

    escola_id = _school_id(current_user)

    turmas: list[Turma] = []
    if todas_turmas:
        # Resolvido inteiramente no backend: o cliente nunca escolhe a lista
        # quando marca "todas as turmas", para nao poder incluir turma alheia.
        turmas = _resolver_turmas_todas(db, escola_id, current_user)
    elif turma_ids:
        ids = []
        for raw in turma_ids.split(","):
            raw = raw.strip()
            if not raw:
                continue
            try:
                ids.append(int(raw))
            except ValueError:
                raise HTTPException(422, f"turma_id invalido: {raw}")
        for turma_id in ids:
            turmas.append(_ensure_turma_para_atividade(db, turma_id, escola_id, current_user))

    if not turmas:
        raise HTTPException(422, "Selecione ao menos uma turma destinataria")

    # Vincular disciplina/bimestre (pra nota da entrega contar no boletim) so
    # faz sentido quando a atividade vai pra uma unica turma - uma Disciplina
    # pertence a uma turma so, "todas as turmas" nao teria como decidir qual
    # disciplina usar em cada uma.
    if disciplina_id is not None:
        if len(turmas) != 1:
            raise HTTPException(422, "Para vincular disciplina/bimestre (nota no boletim), selecione uma unica turma")
        if not bimestre:
            raise HTTPException(422, "Informe o bimestre para vincular a disciplina")
        if bimestre not in (1, 2, 3, 4):
            raise HTTPException(422, "Bimestre deve ser 1, 2, 3 ou 4")
        disciplina = db.query(Disciplina).filter(Disciplina.id == disciplina_id, Disciplina.ativo == True).first()
        if not disciplina or disciplina.turma_id != turmas[0].id:
            raise HTTPException(422, "Disciplina nao pertence a turma selecionada")
        if current_user.perfil.value == "professor":
            if not current_user.professor or disciplina.professor_id != current_user.professor.id:
                raise HTTPException(403, "Professor nao vinculado a esta disciplina")
        if slot_nota and slot_nota not in notas_service.SLOTS_VALIDOS:
            raise HTTPException(422, "slot_nota invalido")
        ano_letivo = ano_letivo or date.today().year
    else:
        bimestre = None
        ano_letivo = None
        slot_nota = None

    link_preview_titulo = None
    link_preview_icone_url = None
    if link:
        preview = await fetch_link_preview(link)
        if preview:
            link_preview_titulo = preview.get("titulo")
            link_preview_icone_url = preview.get("icone_url")

    atividade = Atividade(
        escola_id=escola_id,
        autor_id=current_user.id,
        titulo=titulo,
        descricao=descricao,
        link=link,
        link_preview_titulo=link_preview_titulo,
        link_preview_icone_url=link_preview_icone_url,
        disciplina_id=disciplina_id,
        bimestre=bimestre,
        ano_letivo=ano_letivo,
        slot_nota=slot_nota,
    )
    db.add(atividade)
    db.flush()

    turma_ids_vistos = set()
    for turma in turmas:
        if turma.id in turma_ids_vistos:
            continue
        turma_ids_vistos.add(turma.id)
        db.add(AtividadeTurma(atividade_id=atividade.id, turma_id=turma.id))

    db.commit()
    db.refresh(atividade)
    return _atividade_to_dict(atividade)


@router.get("/")
def list_atividades(
    turma_id: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    escola_id = _school_id(current_user)
    perfil = current_user.perfil.value

    if perfil == "admin":
        raise HTTPException(403, "Acesso negado para este perfil")

    if perfil in ("aluno", "responsavel"):
        aluno = current_user.aluno
        if perfil == "responsavel":
            aluno = current_user.responsavel.aluno if current_user.responsavel else None
        if not aluno or not aluno.turma_id:
            raise HTTPException(403, "Sem turma vinculada")
        q = (
            db.query(Atividade)
            .join(AtividadeTurma, AtividadeTurma.atividade_id == Atividade.id)
            .filter(Atividade.escola_id == escola_id, AtividadeTurma.turma_id == aluno.turma_id)
        )
        atividades = q.order_by(Atividade.created_at.desc()).all()
        result = []
        for a in atividades:
            entry = _atividade_to_dict(a)
            entrega = db.query(AtividadeEntrega).filter(
                AtividadeEntrega.atividade_id == a.id,
                AtividadeEntrega.aluno_id == aluno.id,
            ).first()
            entry["entrega"] = {
                "id": entrega.id, "status": entrega.status, "nota": entrega.nota,
            } if entrega else None
            result.append(entry)
        return result

    # professor/coordenador/diretor: veem as atividades da propria escola
    q = db.query(Atividade).filter(Atividade.escola_id == escola_id)
    if turma_id:
        q = q.join(AtividadeTurma, AtividadeTurma.atividade_id == Atividade.id).filter(
            AtividadeTurma.turma_id == turma_id
        )
    atividades = q.order_by(Atividade.created_at.desc()).all()
    return [_atividade_to_dict(a) for a in atividades]


def _get_atividade_or_404(db: Session, atividade_id: int) -> Atividade:
    atividade = db.query(Atividade).filter(Atividade.id == atividade_id).first()
    if not atividade:
        raise HTTPException(404, "Atividade nao encontrada")
    return atividade


@router.get("/{atividade_id}")
def get_atividade(
    atividade_id: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    atividade = _get_atividade_or_404(db, atividade_id)
    escola_id = _school_id(current_user)
    perfil = current_user.perfil.value

    if perfil in ("aluno", "responsavel"):
        aluno = current_user.aluno
        if perfil == "responsavel":
            aluno = current_user.responsavel.aluno if current_user.responsavel else None
        if not aluno or not aluno.turma_id:
            raise HTTPException(403, "Sem turma vinculada")
        turma_ids_atividade = {t.turma_id for t in atividade.turmas}
        if aluno.turma_id not in turma_ids_atividade:
            raise HTTPException(403, "Atividade nao destinada a sua turma")
        entry = _atividade_to_dict(atividade)
        entrega = db.query(AtividadeEntrega).filter(
            AtividadeEntrega.atividade_id == atividade.id,
            AtividadeEntrega.aluno_id == aluno.id,
        ).first()
        entry["entrega"] = _entrega_to_dict(entrega) if entrega else None
        return entry

    if atividade.escola_id != escola_id:
        raise HTTPException(403, "Acesso negado")

    entry = _atividade_to_dict(atividade)
    turma_ids_atividade = [t.turma_id for t in atividade.turmas]
    alunos = db.query(Aluno).filter(Aluno.turma_id.in_(turma_ids_atividade)).all() if turma_ids_atividade else []
    entregas_por_aluno = {
        e.aluno_id: e for e in db.query(AtividadeEntrega).filter(AtividadeEntrega.atividade_id == atividade.id).all()
    }
    entregas = []
    for aluno in alunos:
        entrega = entregas_por_aluno.get(aluno.id)
        if entrega:
            entregas.append(_entrega_to_dict(entrega))
        else:
            entregas.append({
                "id": None, "aluno_id": aluno.id,
                "aluno_nome": aluno.usuario.nome if aluno.usuario else None,
                "status": "pendente", "nota": None,
                "entregue_em": None, "avaliado_em": None, "arquivos": [],
            })
    entry["entregas"] = entregas
    return entry


@router.post("/{atividade_id}/entregas")
async def enviar_entrega(
    atividade_id: int,
    arquivos: list[UploadFile] = File(...),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("aluno")),
    _: Usuario = Depends(block_support_mode),
):
    if not current_user.aluno:
        raise HTTPException(403, "Perfil de aluno nao encontrado")
    aluno = current_user.aluno
    atividade = _get_atividade_or_404(db, atividade_id)

    turma_ids_atividade = {t.turma_id for t in atividade.turmas}
    if not aluno.turma_id or aluno.turma_id not in turma_ids_atividade:
        raise HTTPException(403, "Atividade nao destinada a sua turma")

    arquivos_validos = [a for a in arquivos if a and a.filename]
    if not arquivos_validos:
        raise HTTPException(422, "Envie ao menos um arquivo")

    entrega = db.query(AtividadeEntrega).filter(
        AtividadeEntrega.atividade_id == atividade_id,
        AtividadeEntrega.aluno_id == aluno.id,
    ).first()
    arquivos_existentes = len(entrega.arquivos) if entrega else 0
    if arquivos_existentes + len(arquivos_validos) > MAX_FILES_PER_ENTREGA:
        raise HTTPException(422, f"Limite de {MAX_FILES_PER_ENTREGA} arquivos por entrega excedido")

    # Valida TODOS os arquivos do lote antes de salvar qualquer um: se um for
    # invalido, o lote inteiro e' rejeitado (nao salvamos parcialmente).
    conteudos = []
    for arquivo in arquivos_validos:
        content = await validar_upload_atividade(arquivo)
        conteudos.append((arquivo, content))

    if not entrega:
        entrega = AtividadeEntrega(atividade_id=atividade_id, aluno_id=aluno.id, status="pendente")
        db.add(entrega)
        db.flush()

    for arquivo, content in conteudos:
        ext = arquivo.filename.rsplit(".", 1)[-1].lower()
        fname = f"{uuid.uuid4()}.{ext}"
        storage.save_bytes("atividades", fname, content)
        db.add(AtividadeEntregaArquivo(
            entrega_id=entrega.id,
            nome_original=arquivo.filename,
            caminho_armazenado=f"{UPLOAD_DIR}/{fname}",
            mime_type=arquivo.content_type or "",
            tamanho_bytes=len(content),
        ))

    # Decisao de produto: reenviar uma entrega ja avaliada volta o status para
    # "entregue" e zera a nota anterior, pois o trabalho mudou e precisa ser
    # reavaliado pelo professor/coordenador/diretor.
    entrega.status = "entregue"
    entrega.entregue_em = datetime.now(timezone.utc)
    entrega.nota = None
    entrega.avaliado_em = None
    entrega.avaliado_por = None
    # A nota antiga nao vale mais ate ser reavaliada - tira do calculo do
    # boletim em vez de deixar uma nota desatualizada contando na media.
    notas_service.remover_componentes_de_origem(db, origem="atividade", origem_entrega_ids=[entrega.id])

    db.commit()
    db.refresh(entrega)
    return _entrega_to_dict(entrega)


@router.put("/{atividade_id}/entregas/{entrega_id}/avaliar")
def avaliar_entrega(
    atividade_id: int,
    entrega_id: int,
    nota: float = Form(...),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("professor", "coordenador", "diretor")),
    _: Usuario = Depends(block_support_mode),
):
    if not (0 <= nota <= 10):
        raise HTTPException(422, "Nota deve estar entre 0 e 10")

    atividade = _get_atividade_or_404(db, atividade_id)
    entrega = db.query(AtividadeEntrega).filter(
        AtividadeEntrega.id == entrega_id,
        AtividadeEntrega.atividade_id == atividade_id,
    ).first()
    if not entrega:
        raise HTTPException(404, "Entrega nao encontrada")

    escola_id = _school_id(current_user)
    if atividade.escola_id != escola_id:
        raise HTTPException(403, "Acesso negado")

    perfil = current_user.perfil.value
    # Regra de produto: o professor pode avaliar se for o autor original da
    # atividade OU se leciona (tem disciplina ativa) em alguma das turmas
    # destinatarias - varios professores atendem a mesma turma e precisam
    # poder corrigir atividades postadas por colegas para a mesma sala.
    # Coordenador/diretor da MESMA escola podem avaliar qualquer atividade
    # (supervisao pedagogica).
    if perfil == "professor" and atividade.autor_id != current_user.id:
        turma_ids = [t.turma_id for t in atividade.turmas]
        leciona_turma = bool(current_user.professor) and bool(turma_ids) and db.query(Disciplina).filter(
            Disciplina.turma_id.in_(turma_ids),
            Disciplina.professor_id == current_user.professor.id,
            Disciplina.ativo == True,
        ).first()
        if not leciona_turma:
            raise HTTPException(403, "Apenas o professor autor ou um professor da turma pode avaliar esta atividade")

    entrega.nota = nota
    entrega.status = "avaliado"
    entrega.avaliado_em = datetime.now(timezone.utc)
    entrega.avaliado_por = current_user.id
    if atividade.disciplina_id and atividade.bimestre and atividade.ano_letivo:
        if atividade.slot_nota:
            notas_service.aplicar_nota_slot(
                db,
                aluno_id=entrega.aluno_id,
                disciplina_id=atividade.disciplina_id,
                bimestre=atividade.bimestre,
                ano_letivo=atividade.ano_letivo,
                slot=atividade.slot_nota,
                valor=nota,
            )
        else:
            notas_service.upsert_componente(
                db,
                aluno_id=entrega.aluno_id,
                disciplina_id=atividade.disciplina_id,
                bimestre=atividade.bimestre,
                ano_letivo=atividade.ano_letivo,
                origem="atividade",
                origem_entrega_id=entrega.id,
                valor=nota,
            )
    db.commit()
    db.refresh(entrega)
    return _entrega_to_dict(entrega)


@router.delete("/{atividade_id}")
def delete_atividade(
    atividade_id: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("professor", "coordenador", "diretor")),
    _: Usuario = Depends(block_support_mode),
):
    atividade = _get_atividade_or_404(db, atividade_id)
    escola_id = _school_id(current_user)
    if atividade.escola_id != escola_id:
        raise HTTPException(403, "Acesso negado")

    perfil = current_user.perfil.value
    # So o autor original pode apagar a atividade (diferente de avaliar, que
    # qualquer professor da turma pode fazer); coordenador/diretor podem
    # apagar qualquer atividade da escola (supervisao pedagogica).
    if perfil == "professor" and atividade.autor_id != current_user.id:
        raise HTTPException(403, "Apenas o professor autor pode apagar esta atividade")

    entrega_ids = [e.id for e in atividade.entregas]
    notas_service.remover_componentes_de_origem(db, origem="atividade", origem_entrega_ids=entrega_ids)
    turma_ids = [t.turma_id for t in atividade.turmas]
    db.delete(atividade)
    db.commit()
    if turma_ids:
        for aluno in db.query(Aluno).filter(Aluno.turma_id.in_(turma_ids)).all():
            realtime.push_to_user(aluno.usuario_id, {"type": "conteudo_removido", "rota": "mural"})
    return {"ok": True}
