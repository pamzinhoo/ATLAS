from datetime import datetime
import hashlib
import io
import os
import uuid
from typing import Optional
from xml.sax.saxutils import escape as _xesc

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from database import get_db
from models.models import Aluno, Disciplina, Documento, Frequencia, Nota, Usuario
from services import storage
from utils.security import block_support_mode, get_current_user, require_perfil

router = APIRouter(tags=["Documentos"])

UPLOAD_DIR = "uploads/documentos"
os.makedirs(UPLOAD_DIR, exist_ok=True)


def _scope_documentos_escola(q, current_user: Usuario):
    if not current_user.escola_id:
        raise HTTPException(403, "Usuario sem escola vinculada")
    return q.join(Aluno, Documento.aluno_id == Aluno.id).join(
        Usuario, Aluno.usuario_id == Usuario.id
    ).filter(Usuario.escola_id == current_user.escola_id)


def _ensure_documento_escola(doc: Documento, current_user: Usuario):
    if not current_user.escola_id:
        raise HTTPException(403, "Sem permissao")
    escola_id = doc.aluno.usuario.escola_id if doc.aluno and doc.aluno.usuario else None
    if escola_id != current_user.escola_id:
        raise HTTPException(403, "Acesso negado para documento de outra escola")


def _ensure_documento_access(db: Session, doc: Documento, current_user: Usuario):
    perfil = current_user.perfil.value
    if perfil == "aluno":
        if not current_user.aluno or current_user.aluno.id != doc.aluno_id:
            raise HTTPException(403, "Sem permissao")
        return
    if perfil == "responsavel":
        if not current_user.responsavel or current_user.responsavel.aluno_id != doc.aluno_id:
            raise HTTPException(403, "Sem permissao")
        return
    aluno = doc.aluno
    if perfil == "professor":
        # Documentos oficiais/PDFs são dados administrativos do aluno.
        # Professor não baixa documento privado; use notas/tarefas para dados pedagógicos.
        raise HTTPException(403, "Sem permissao")
    if perfil in ("coordenador", "diretor"):
        _ensure_documento_escola(doc, current_user)
        return
    raise HTTPException(403, "Sem permissao")


@router.get("/")
def list_documentos(
    aluno_id: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    if current_user.perfil.value not in ("aluno", "responsavel", "coordenador", "diretor"):
        raise HTTPException(403, "Acesso negado para este perfil")
    q = db.query(Documento)
    if current_user.perfil.value == "aluno":
        if not current_user.aluno:
            raise HTTPException(403, "Aluno nao vinculado")
        if not current_user.escola_id:
            raise HTTPException(403, "Usuario sem escola vinculada")
        q = q.filter(Documento.aluno_id == current_user.aluno.id)
    elif current_user.perfil.value == "responsavel":
        if not current_user.responsavel or not current_user.responsavel.aluno_id:
            raise HTTPException(403, "Responsavel sem aluno vinculado")
        aluno = current_user.responsavel.aluno
        if not aluno or not aluno.usuario or not aluno.usuario.escola_id:
            raise HTTPException(403, "Responsavel sem aluno/escola vinculada")
        q = q.filter(Documento.aluno_id == current_user.responsavel.aluno_id)
    elif aluno_id:
        aluno = db.query(Aluno).filter(Aluno.id == aluno_id).first()
        if not aluno:
            raise HTTPException(404, "Aluno nao encontrado")
        escola_id = aluno.usuario.escola_id if aluno.usuario else None
        if not current_user.escola_id or escola_id != current_user.escola_id:
            raise HTTPException(403, "Acesso negado")
        q = q.filter(Documento.aluno_id == aluno_id)
    if current_user.perfil.value not in ("aluno", "responsavel"):
        q = _scope_documentos_escola(q, current_user)

    return [{
        "id": d.id,
        "titulo": d.titulo,
        "tipo": d.tipo,
        "assinado": d.assinado,
        "data_assinatura": d.data_assinatura,
        "created_at": str(d.created_at),
        "aluno_id": d.aluno_id,
        "aluno_nome": d.aluno.usuario.nome if d.aluno and d.aluno.usuario else None,
        "aluno_turma_nome": d.aluno.turma.nome if d.aluno and d.aluno.turma else None,
    } for d in q.order_by(Documento.created_at.desc()).all()]


@router.post("/solicitar")
def solicitar_documento(
    tipo: str,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("aluno", "responsavel")),
    _: Usuario = Depends(block_support_mode),
):
    tipos_validos = ["declaracao_matricula", "historico_parcial", "atestado_frequencia"]
    if tipo not in tipos_validos:
        raise HTTPException(400, f"Tipo invalido. Use: {', '.join(tipos_validos)}")

    if current_user.perfil.value == "aluno":
        aluno_id = current_user.aluno.id if current_user.aluno else None
    else:
        aluno_id = current_user.responsavel.aluno_id if current_user.responsavel else None
    if not aluno_id:
        raise HTTPException(403, "Aluno nao encontrado")
    aluno = db.query(Aluno).filter(Aluno.id == aluno_id).first()
    if not aluno:
        raise HTTPException(404, "Aluno nao encontrado")
    if not aluno.usuario or not aluno.usuario.escola_id:
        raise HTTPException(403, "Aluno sem escola vinculada")

    titulos = {
        "declaracao_matricula": "Declaracao de Matricula",
        "historico_parcial": "Historico Escolar Parcial",
        "atestado_frequencia": "Atestado de Frequencia",
    }
    doc = Documento(
        aluno_id=aluno_id,
        escola_id=aluno.usuario.escola_id if aluno.usuario else None,
        titulo=f"{titulos[tipo]} - Solicitado",
        tipo=tipo,
        conteudo="pendente",
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return {"id": doc.id, "titulo": doc.titulo, "tipo": tipo}


@router.post("/{documento_id}/assinar")
def assinar_documento(
    documento_id: int,
    arquivo: UploadFile = File(None),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("coordenador", "diretor")),
    _: Usuario = Depends(block_support_mode),
):
    doc = db.query(Documento).filter(Documento.id == documento_id).first()
    if not doc:
        raise HTTPException(404, "Documento nao encontrado")
    _ensure_documento_escola(doc, current_user)
    if not arquivo or not arquivo.filename:
        raise HTTPException(400, "Anexe um arquivo PDF antes de assinar.")

    # V-07: limite de tamanho para documentos oficiais
    raw_content = arquivo.file.read()
    if len(raw_content) > 10 * 1024 * 1024:  # 10 MB
        raise HTTPException(400, "Arquivo muito grande. Limite: 10 MB")
    ext = os.path.splitext(arquivo.filename)[1].lower()
    content_type = (arquivo.content_type or "").lower()
    if ext != ".pdf" or content_type != "application/pdf" or not raw_content.startswith(b"%PDF"):
        raise HTTPException(400, "Anexe apenas arquivos PDF validos.")

    fname = f"documento_{documento_id}_{uuid.uuid4().hex}.pdf"
    storage.save_bytes("documentos", fname, raw_content)

    doc.assinado = True
    doc.data_assinatura = str(datetime.now().date())
    doc.arquivo_url = f"/uploads/documentos/{fname}"
    raw = f"{doc.id}-{doc.aluno_id}-{doc.tipo}-{current_user.id}-{doc.data_assinatura}"
    doc.assinatura_hash = hashlib.sha256(raw.encode()).hexdigest()
    db.commit()
    return {"assinado": True, "hash": doc.assinatura_hash[:16] + "..."}


@router.get("/{documento_id}/pdf")
def gerar_documento_pdf(
    documento_id: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer

    doc = db.query(Documento).filter(Documento.id == documento_id).first()
    if not doc:
        raise HTTPException(404, "Documento nao encontrado")

    _ensure_documento_access(db, doc, current_user)

    aluno = db.query(Aluno).filter(Aluno.id == doc.aluno_id).first()
    if not aluno:
        raise HTTPException(404, "Aluno nao encontrado")

    escola = aluno.usuario.escola if aluno.usuario and aluno.usuario.escola else None
    escola_nome = _xesc(escola.nome if escola else "Sistema ATLAS")

    buffer = io.BytesIO()
    pdf = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=3 * cm,
        rightMargin=3 * cm,
        topMargin=3 * cm,
        bottomMargin=3 * cm,
    )
    styles = getSampleStyleSheet()
    azul = colors.HexColor("#1e40af")
    cinza = colors.HexColor("#64748b")

    title_s = ParagraphStyle("t", parent=styles["Normal"], fontSize=16, fontName="Helvetica-Bold", textColor=azul, alignment=TA_CENTER, spaceAfter=4)
    subtitle_s = ParagraphStyle("s", parent=styles["Normal"], fontSize=11, textColor=cinza, alignment=TA_CENTER, spaceAfter=20)
    body_s = ParagraphStyle("b", parent=styles["Normal"], fontSize=11, leading=18, alignment=TA_JUSTIFY, spaceAfter=10)
    footer_s = ParagraphStyle("f", parent=styles["Normal"], fontSize=8, textColor=cinza, alignment=TA_CENTER)

    titulos_doc = {
        "declaracao_matricula": "DECLARACAO DE MATRICULA",
        "historico_parcial": "HISTORICO ESCOLAR PARCIAL",
        "atestado_frequencia": "ATESTADO DE FREQUENCIA",
    }
    titulo_doc = _xesc(titulos_doc.get(doc.tipo, doc.titulo.upper()))

    aluno_nome = _xesc(aluno.usuario.nome if aluno.usuario else "-")
    matricula = _xesc(aluno.matricula or "-")
    turma_nome = _xesc(aluno.turma.nome if aluno.turma else "-")
    ano = datetime.now().year
    hoje = datetime.now().strftime("%d/%m/%Y")

    if doc.tipo == "declaracao_matricula":
        texto = (
            f"Declaramos para os devidos fins que <b>{aluno_nome}</b>, matricula <b>{matricula}</b>, "
            f"encontra-se regularmente matriculado(a) na turma <b>{turma_nome}</b>, no ano letivo de <b>{ano}</b>."
        )
    elif doc.tipo == "atestado_frequencia":
        total_aulas = db.query(Frequencia).filter(Frequencia.aluno_id == aluno.id).count()
        presencas = db.query(Frequencia).filter(Frequencia.aluno_id == aluno.id, Frequencia.presente == True).count()
        freq_pct = round(presencas / total_aulas * 100, 1) if total_aulas > 0 else 0
        texto = (
            f"Atestamos que o(a) aluno(a) <b>{aluno_nome}</b>, matricula <b>{matricula}</b>, "
            f"turma <b>{turma_nome}</b>, apresenta frequencia de <b>{freq_pct}%</b> no ano letivo de <b>{ano}</b>."
        )
    else:
        notas = db.query(Nota).filter(Nota.aluno_id == aluno.id, Nota.ano_letivo == ano).all()
        linhas = []
        for n in notas:
            disc = _xesc(n.disciplina.nome if n.disciplina else f"Disciplina {n.disciplina_id}")
            linhas.append(f"{disc} - {n.bimestre}o bimestre: media {n.media or '-'}")
        resumo = "; ".join(linhas) if linhas else "Nenhuma nota lancada"
        texto = (
            f"Historico parcial de <b>{aluno_nome}</b>, matricula <b>{matricula}</b>, "
            f"turma <b>{turma_nome}</b>, ano letivo <b>{ano}</b>. Desempenho registrado: {resumo}."
        )

    elements = [
        Paragraph(escola_nome.upper(), title_s),
        Paragraph(titulo_doc, subtitle_s),
        HRFlowable(width="100%", thickness=1.5, color=azul),
        Spacer(1, 1 * cm),
        Paragraph(texto, body_s),
        Spacer(1, 1.5 * cm),
        Paragraph(f"Emitido em {hoje}.", body_s),
    ]

    if doc.assinado and doc.assinatura_hash:
        elements.append(Spacer(1, 2 * cm))
        elements.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor("#e2e8f0")))
        elements.append(Spacer(1, 0.3 * cm))
        elements.append(Paragraph("Documento assinado digitalmente pelo Sistema ATLAS 2.0", footer_s))
        elements.append(Paragraph(f"Hash: {doc.assinatura_hash}", footer_s))

    elements.append(Spacer(1, 3 * cm))
    elements.append(Paragraph("_________________________________", ParagraphStyle("ass", parent=styles["Normal"], alignment=TA_CENTER)))
    elements.append(Paragraph("Assinatura da Direcao / Coordenacao", ParagraphStyle("assn", parent=styles["Normal"], fontSize=9, textColor=cinza, alignment=TA_CENTER)))

    pdf.build(elements)
    buffer.seek(0)
    final_buffer = buffer

    if doc.arquivo_url:
        merged = _merge_pdf_if_possible(buffer, doc.arquivo_url)
        if merged is not None:
            final_buffer = merged

    return StreamingResponse(
        final_buffer,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={doc.tipo}_{matricula}.pdf"},
    )


def _merge_pdf_if_possible(base_buffer: io.BytesIO, arquivo_url: str):
    try:
        from pypdf import PdfReader, PdfWriter
    except Exception:
        try:
            from PyPDF2 import PdfReader, PdfWriter
        except Exception:
            return None

    # arquivo_url tem o formato "/uploads/documentos/{fname}"
    fname = arquivo_url.rsplit("/", 1)[-1]
    content = storage.read_bytes("documentos", fname)
    if content is None:
        return None

    writer = PdfWriter()
    for page in PdfReader(base_buffer).pages:
        writer.add_page(page)
    for page in PdfReader(io.BytesIO(content)).pages:
        writer.add_page(page)
    merged = io.BytesIO()
    writer.write(merged)
    merged.seek(0)
    return merged
