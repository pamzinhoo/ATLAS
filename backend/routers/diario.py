from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from typing import Optional
import io
from xml.sax.saxutils import escape as _xesc

from database import get_db
from models.models import DiarioClasse, Usuario, Disciplina, Turma
from utils.security import block_support_mode, require_perfil
from utils.export import XLSX_MEDIA_TYPE, build_xlsx

router = APIRouter(tags=["Diario de Classe"])


def _query_diario(
    db: Session,
    current_user: Usuario,
    turma_id: Optional[int] = None,
    disciplina_id: Optional[int] = None,
    data_inicio: Optional[str] = None,
    data_fim: Optional[str] = None,
    aula_numero: Optional[int] = None,
):
    q = db.query(DiarioClasse)
    if not current_user.escola_id:
        raise HTTPException(403, "Usuario sem escola vinculada")
    q = q.filter(DiarioClasse.escola_id == current_user.escola_id)

    if current_user.perfil.value == "professor" and current_user.professor:
        disc_ids = [d.id for d in current_user.professor.disciplinas]
        if not disc_ids:
            return q.filter(DiarioClasse.id == -1)
        q = q.filter(DiarioClasse.disciplina_id.in_(disc_ids))

    if turma_id:
        q = q.filter(DiarioClasse.turma_id == turma_id)
    if disciplina_id:
        q = q.filter(DiarioClasse.disciplina_id == disciplina_id)
    if aula_numero is not None:
        q = q.filter(DiarioClasse.aula_numero == aula_numero)
    if data_inicio:
        q = q.filter(DiarioClasse.data >= data_inicio)
    if data_fim:
        q = q.filter(DiarioClasse.data <= data_fim)
    return q


@router.get("/")
def list_diario(
    turma_id: Optional[int] = None,
    disciplina_id: Optional[int] = None,
    data_inicio: Optional[str] = None,
    data_fim: Optional[str] = None,
    aula_numero: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("professor", "coordenador", "diretor")),
):
    entradas = _query_diario(
        db, current_user, turma_id, disciplina_id, data_inicio, data_fim, aula_numero
    ).order_by(DiarioClasse.data.desc(), DiarioClasse.aula_numero.asc()).all()

    autores = {
        user.id: user.nome
        for user in db.query(Usuario).filter(Usuario.id.in_([e.criado_por for e in entradas])).all()
    } if entradas else {}

    return [{
        "id": e.id,
        "data": e.data,
        "disciplina_id": e.disciplina_id,
        "disciplina_nome": e.disciplina.nome if e.disciplina else None,
        "turma_id": e.turma_id,
        "turma_nome": e.turma.nome if e.turma else None,
        "conteudo_ministrado": e.conteudo_ministrado,
        "observacoes": e.observacoes,
        "aula_numero": e.aula_numero,
        "criado_por": e.criado_por,
        "autor_nome": autores.get(e.criado_por, f"Usuario {e.criado_por}"),
        "created_at": str(e.created_at),
    } for e in entradas]


@router.post("/")
def create_entrada(
    data: str,
    disciplina_id: int,
    turma_id: int,
    conteudo_ministrado: str,
    observacoes: str = None,
    aula_numero: int = None,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("professor", "coordenador", "diretor")),
    _: Usuario = Depends(block_support_mode),
):
    disciplina = db.query(Disciplina).filter(Disciplina.id == disciplina_id).first()
    turma = db.query(Turma).filter(Turma.id == turma_id).first()
    if not disciplina or not turma:
        raise HTTPException(404, "Turma ou disciplina nao encontrada")
    if disciplina.turma_id != turma_id:
        raise HTTPException(400, "A disciplina nao pertence a turma informada")
    if disciplina.turma and disciplina.turma.escola_id != turma.escola_id:
        raise HTTPException(400, "A disciplina nao pertence a escola da turma informada")
    if not current_user.escola_id:
        raise HTTPException(403, "Usuario sem escola vinculada")
    if turma.escola_id != current_user.escola_id:
        raise HTTPException(403, "Acesso negado para outra escola")
    if current_user.perfil.value == "professor":
        if not current_user.professor or disciplina.professor_id != current_user.professor.id:
            raise HTTPException(403, "Professor nao vinculado a esta disciplina")

    existing_q = db.query(DiarioClasse).filter(
        DiarioClasse.disciplina_id == disciplina_id,
        DiarioClasse.turma_id == turma_id,
        DiarioClasse.data == data,
    )
    if aula_numero is not None:
        existing_q = existing_q.filter(DiarioClasse.aula_numero == aula_numero)
    existing = existing_q.first()
    if existing:
        raise HTTPException(400, "Ja existe registro para esta aula. Use editar para atualizar.")

    entrada = DiarioClasse(
        escola_id=turma.escola_id,
        disciplina_id=disciplina_id,
        turma_id=turma_id,
        criado_por=current_user.id,
        data=data,
        conteudo_ministrado=conteudo_ministrado,
        observacoes=observacoes,
        aula_numero=aula_numero,
    )
    db.add(entrada)
    db.commit()
    db.refresh(entrada)
    return {"id": entrada.id, "data": entrada.data}


@router.put("/{entrada_id}")
def update_entrada(
    entrada_id: int,
    conteudo_ministrado: str = None,
    observacoes: str = None,
    aula_numero: int = None,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("professor", "coordenador", "diretor")),
    _: Usuario = Depends(block_support_mode),
):
    entrada = db.query(DiarioClasse).filter(DiarioClasse.id == entrada_id).first()
    if not entrada:
        raise HTTPException(404, "Entrada nao encontrada")
    if not current_user.escola_id:
        raise HTTPException(403, "Usuario sem escola vinculada")
    if entrada.escola_id != current_user.escola_id:
        raise HTTPException(403, "Acesso negado")
    if current_user.perfil.value == "professor":
        if not current_user.professor:
            raise HTTPException(403, "Professor sem vinculo")
        disciplina = entrada.disciplina or db.query(Disciplina).filter(Disciplina.id == entrada.disciplina_id).first()
        if not disciplina or disciplina.professor_id != current_user.professor.id:
            raise HTTPException(403, "Professor nao vinculado a esta entrada")
    if conteudo_ministrado is not None:
        entrada.conteudo_ministrado = conteudo_ministrado
    if observacoes is not None:
        entrada.observacoes = observacoes
    if aula_numero is not None:
        entrada.aula_numero = aula_numero
    db.commit()
    return {"ok": True}


@router.delete("/{entrada_id}")
def delete_entrada(
    entrada_id: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("coordenador", "diretor")),
    _: Usuario = Depends(block_support_mode),
):
    entrada = db.query(DiarioClasse).filter(DiarioClasse.id == entrada_id).first()
    if not entrada:
        raise HTTPException(404, "Entrada nao encontrada")
    if not current_user.escola_id:
        raise HTTPException(403, "Usuario sem escola vinculada")
    if entrada.escola_id != current_user.escola_id:
        raise HTTPException(403, "Acesso negado")
    db.delete(entrada)
    db.commit()
    return {"ok": True}


@router.get("/pdf")
def diario_pdf(
    turma_id: int,
    disciplina_id: Optional[int] = None,
    data_inicio: Optional[str] = None,
    data_fim: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("professor", "coordenador", "diretor")),
):
    from reportlab.lib.pagesizes import A4
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    from reportlab.lib.units import cm

    entradas = _query_diario(
        db, current_user, turma_id, disciplina_id, data_inicio, data_fim
    ).order_by(DiarioClasse.data.asc(), DiarioClasse.aula_numero.asc()).all()
    if not entradas:
        raise HTTPException(404, "Nenhum registro encontrado para gerar o PDF")

    autores = {
        user.id: user.nome
        for user in db.query(Usuario).filter(Usuario.id.in_([e.criado_por for e in entradas])).all()
    }

    turma_nome = _xesc(entradas[0].turma.nome if entradas[0].turma else f"Turma {turma_id}")
    disciplina_nome = _xesc(
        entradas[0].disciplina.nome if disciplina_id and entradas[0].disciplina else "Todas as disciplinas"
    )

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=1.5 * cm, rightMargin=1.5 * cm, topMargin=1.5 * cm, bottomMargin=1.5 * cm)
    styles = getSampleStyleSheet()
    title = ParagraphStyle("title", parent=styles["Heading1"], fontSize=16, textColor=colors.HexColor("#1e40af"))
    small = ParagraphStyle("small", parent=styles["Normal"], fontSize=9, leading=12)

    rows = [["Data", "Aula", "Disciplina", "Autor", "Conteudo / Observacoes"]]
    for e in entradas:
        resumo = _xesc(e.conteudo_ministrado or "")
        if e.observacoes:
            resumo = f"{resumo}<br/><font size='8' color='#64748b'>Obs.: {_xesc(e.observacoes)}</font>"
        rows.append([
            e.data,
            str(e.aula_numero or "-"),
            _xesc(e.disciplina.nome if e.disciplina else f"Disciplina {e.disciplina_id}"),
            _xesc(autores.get(e.criado_por, f"Usuario {e.criado_por}")),
            Paragraph(resumo, small),
        ])

    table = Table(rows, colWidths=[2.2 * cm, 1.5 * cm, 3.8 * cm, 3.5 * cm, 7.5 * cm], repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e40af")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))

    elements = [
        Paragraph("Diario de Classe", title),
        Spacer(1, 0.2 * cm),
        Paragraph(f"Turma: {turma_nome}", styles["Normal"]),
        Paragraph(f"Disciplina: {disciplina_nome}", styles["Normal"]),
        Paragraph(f"Periodo: {data_inicio or '-'} a {data_fim or '-'}", styles["Normal"]),
        Spacer(1, 0.4 * cm),
        table,
    ]
    doc.build(elements)
    buffer.seek(0)
    return StreamingResponse(
        buffer,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=diario_turma_{turma_id}.pdf"},
    )


def _build_relatorio_cumprimento(db: Session, current_user: Usuario, turma_id: int) -> dict:
    """Busca e agrega os dados do relatorio de cumprimento de diario.

    Compartilhado pelos endpoints JSON, PDF e XLSX para evitar duplicar a
    query/autorizacao ja aplicada em `_query_diario`.
    """
    entradas = _query_diario(db, current_user, turma_id=turma_id).all()
    por_disciplina = {}
    for e in entradas:
        disc = e.disciplina.nome if e.disciplina else f"Disciplina {e.disciplina_id}"
        if disc not in por_disciplina:
            por_disciplina[disc] = {"total_aulas": 0, "entradas": []}
        por_disciplina[disc]["total_aulas"] += 1
        por_disciplina[disc]["entradas"].append({
            "data": e.data,
            "conteudo": e.conteudo_ministrado,
            "aula_numero": e.aula_numero,
        })
    return {"turma_id": turma_id, "disciplinas": por_disciplina}


@router.get("/relatorio/{turma_id}")
def relatorio_cumprimento(
    turma_id: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("coordenador", "diretor")),
):
    return _build_relatorio_cumprimento(db, current_user, turma_id)


@router.get("/relatorio/{turma_id}/xlsx")
def relatorio_cumprimento_xlsx(
    turma_id: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("coordenador", "diretor")),
):
    dados = _build_relatorio_cumprimento(db, current_user, turma_id)
    por_disciplina = dados["disciplinas"]
    if not por_disciplina:
        raise HTTPException(404, "Nenhum registro encontrado para gerar o relatorio")

    headers = ["Disciplina", "Total de Aulas", "Data", "Aula Numero", "Conteudo Ministrado"]
    rows = []
    for disc, info in por_disciplina.items():
        for entrada in info["entradas"]:
            rows.append([
                disc,
                info["total_aulas"],
                entrada["data"],
                entrada["aula_numero"],
                entrada["conteudo"],
            ])

    content = build_xlsx(headers, rows, sheet_name="Cumprimento Diario")
    return StreamingResponse(
        io.BytesIO(content),
        media_type=XLSX_MEDIA_TYPE,
        headers={"Content-Disposition": f"attachment; filename=relatorio_diario_turma_{turma_id}.xlsx"},
    )
