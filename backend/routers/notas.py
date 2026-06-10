from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from typing import List, Optional
import io
from database import get_db
from models.models import Nota, Aluno, Disciplina, Auditoria, Usuario, Frequencia
from schemas.schemas import NotaCreate, NotaOut, NotaUpdate
from utils.security import decode_token, get_current_user, require_perfil

router = APIRouter(tags=["Notas"])


def _resolve_current_user(
    request: Optional[Request],
    db: Session,
    token: Optional[str] = None,
) -> Usuario:
    headers = request.headers if request is not None else {}
    auth_header = headers.get("Authorization", "")
    bearer_token = auth_header[7:].strip() if auth_header.lower().startswith("bearer ") else None
    raw_token = bearer_token or token
    if not raw_token:
        raise HTTPException(401, "Token de acesso ausente")

    payload = decode_token(raw_token)
    if payload.get("type") != "access":
        raise HTTPException(401, "Token invalido")

    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(401, "Token invalido")

    user = db.query(Usuario).filter(Usuario.id == int(user_id)).first()
    if not user or not user.ativo:
        raise HTTPException(401, "Usuario nao encontrado ou inativo")
    return user


def calcular_media(n1, n2, rec):
    if n1 is None and n2 is None:
        return None
    base = ((n1 or 0) + (n2 or 0)) / 2
    if base < 6.0 and rec is not None:
        return round(max(base, rec), 2)
    return round(base, 2)


def _ensure_aluno_escola(db: Session, aluno_id: int, current_user: Usuario) -> Aluno:
    """V-03: resolve aluno e valida que pertence à escola do usuário."""
    aluno = db.query(Aluno).filter(Aluno.id == aluno_id).first()
    if not aluno:
        raise HTTPException(404, "Aluno não encontrado")
    if current_user.perfil.value != "admin" and current_user.escola_id:
        escola_id = aluno.usuario.escola_id if aluno.usuario else None
        if escola_id != current_user.escola_id:
            raise HTTPException(403, "Acesso negado: aluno de outra escola")
    return aluno


@router.get("/", response_model=List[NotaOut])
def list_notas(
    aluno_id: Optional[int] = None,
    disciplina_id: Optional[int] = None,
    bimestre: Optional[int] = None,
    ano_letivo: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    q = db.query(Nota)
    if current_user.perfil.value == "aluno":
        if not current_user.aluno:
            return []
        q = q.filter(Nota.aluno_id == current_user.aluno.id)
    elif current_user.perfil.value == "responsavel":
        if not current_user.responsavel or not current_user.responsavel.aluno_id:
            return []
        q = q.filter(Nota.aluno_id == current_user.responsavel.aluno_id)
    else:
        if aluno_id:
            # V-03: valida escola antes de filtrar por aluno específico
            _ensure_aluno_escola(db, aluno_id, current_user)
            q = q.filter(Nota.aluno_id == aluno_id)
        elif current_user.perfil.value != "admin" and current_user.escola_id:
            # sem aluno_id: restringe à escola do profissional
            q = q.join(Aluno, Nota.aluno_id == Aluno.id).join(
                Usuario, Aluno.usuario_id == Usuario.id
            ).filter(Usuario.escola_id == current_user.escola_id)
    if disciplina_id:
        q = q.filter(Nota.disciplina_id == disciplina_id)
    if bimestre:
        q = q.filter(Nota.bimestre == bimestre)
    if ano_letivo:
        q = q.filter(Nota.ano_letivo == ano_letivo)
    return q.all()


@router.post("/", response_model=NotaOut)
def create_nota(
    body: NotaCreate,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("professor", "coordenador", "diretor", "admin")),
):
    # V-03: valida que o aluno pertence à escola do profissional
    _ensure_aluno_escola(db, body.aluno_id, current_user)

    existing = db.query(Nota).filter(
        Nota.aluno_id == body.aluno_id,
        Nota.disciplina_id == body.disciplina_id,
        Nota.bimestre == body.bimestre,
        Nota.ano_letivo == body.ano_letivo,
    ).first()
    if existing:
        raise HTTPException(400, "Nota já lançada para este bimestre. Use PUT para atualizar.")

    media = calcular_media(body.nota_1, body.nota_2, body.nota_recuperacao)
    nota = Nota(**body.model_dump(), media=media)
    db.add(nota)
    log = Auditoria(usuario_id=current_user.id, acao="lancar_nota",
                    tabela_afetada="notas", dados_novos=body.model_dump())
    db.add(log)
    db.commit()
    db.refresh(nota)
    return nota


@router.put("/{nota_id}", response_model=NotaOut)
def update_nota(
    nota_id: int,
    body: NotaUpdate,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("professor", "coordenador", "diretor", "admin")),
):
    nota = db.query(Nota).filter(Nota.id == nota_id).first()
    if not nota:
        raise HTTPException(404, "Nota não encontrada")
    # V-03: valida escola ao editar
    _ensure_aluno_escola(db, nota.aluno_id, current_user)
    dados_anteriores = {"nota_1": nota.nota_1, "nota_2": nota.nota_2, "nota_recuperacao": nota.nota_recuperacao}
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(nota, k, v)
    nota.media = calcular_media(nota.nota_1, nota.nota_2, nota.nota_recuperacao)
    log = Auditoria(usuario_id=current_user.id, acao="editar_nota",
                    tabela_afetada="notas", registro_id=nota_id,
                    dados_anteriores=dados_anteriores, dados_novos=body.model_dump())
    db.add(log)
    db.commit()
    db.refresh(nota)
    return nota


@router.get("/boletim/{aluno_id}")
def get_boletim(
    aluno_id: int,
    ano_letivo: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    aluno = db.query(Aluno).filter(Aluno.id == aluno_id).first()
    if not aluno:
        raise HTTPException(404, "Aluno não encontrado")

    # V-04: IDOR — valida dono/responsável/escola antes de expor boletim
    perfil = current_user.perfil.value
    if perfil == "aluno":
        if not current_user.aluno or current_user.aluno.id != aluno_id:
            raise HTTPException(403, "Sem permissão")
    elif perfil == "responsavel":
        if not current_user.responsavel or current_user.responsavel.aluno_id != aluno_id:
            raise HTTPException(403, "Sem permissão")
    elif perfil != "admin":
        # professor / coordenador / diretor: mesma escola
        escola_id = aluno.usuario.escola_id if aluno.usuario else None
        if current_user.escola_id and escola_id != current_user.escola_id:
            raise HTTPException(403, "Acesso negado: aluno de outra escola")
    notas = db.query(Nota).filter(Nota.aluno_id == aluno_id, Nota.ano_letivo == ano_letivo).all()
    resultado = {}
    for nota in notas:
        disc_nome = nota.disciplina.nome if nota.disciplina else str(nota.disciplina_id)
        if disc_nome not in resultado:
            resultado[disc_nome] = {}
        resultado[disc_nome][f"bimestre_{nota.bimestre}"] = {
            "nota_1": nota.nota_1, "nota_2": nota.nota_2,
            "recuperacao": nota.nota_recuperacao, "media": nota.media,
        }
    return {
        "aluno": aluno.usuario.nome if aluno.usuario else "",
        "matricula": aluno.matricula,
        "turma": aluno.turma.nome if aluno.turma else "",
        "ano_letivo": ano_letivo,
        "disciplinas": resultado,
    }


@router.get("/boletim/{aluno_id}/pdf")
def get_boletim_pdf(
    aluno_id: int,
    ano_letivo: int,
    request: Request,
    token: Optional[str] = None,
    db: Session = Depends(get_db),
):
    from reportlab.lib.pagesizes import A4
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, HRFlowable
    from reportlab.lib.units import cm
    from reportlab.lib.enums import TA_CENTER
    from datetime import datetime

    current_user = _resolve_current_user(request, db, token)
    aluno = db.query(Aluno).filter(Aluno.id == aluno_id).first()
    if not aluno:
        raise HTTPException(404, "Aluno não encontrado")

    if current_user.perfil.value == "aluno":
        if not current_user.aluno or current_user.aluno.id != aluno_id:
            raise HTTPException(403, "Sem permissão")
    elif current_user.perfil.value == "responsavel":
        if not current_user.responsavel or current_user.responsavel.aluno_id != aluno_id:
            raise HTTPException(403, "Sem permissão")

    notas = db.query(Nota).filter(Nota.aluno_id == aluno_id, Nota.ano_letivo == ano_letivo).all()

    total_aulas = db.query(Frequencia).filter(Frequencia.aluno_id == aluno_id).count()
    presencas = db.query(Frequencia).filter(Frequencia.aluno_id == aluno_id, Frequencia.presente == True).count()
    freq_pct = round(presencas / total_aulas * 100, 1) if total_aulas > 0 else None

    escola = aluno.usuario.escola if aluno.usuario and aluno.usuario.escola else None

    disciplinas = {}
    for nota in notas:
        disc_nome = nota.disciplina.nome if nota.disciplina else f"Disciplina {nota.disciplina_id}"
        if disc_nome not in disciplinas:
            disciplinas[disc_nome] = {}
        disciplinas[disc_nome][nota.bimestre] = nota

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4,
                            leftMargin=2*cm, rightMargin=2*cm,
                            topMargin=2*cm, bottomMargin=2*cm)

    styles = getSampleStyleSheet()
    AZUL        = colors.HexColor("#1e40af")
    AZUL_CLARO  = colors.HexColor("#dbeafe")
    CINZA       = colors.HexColor("#f8fafc")
    VERDE       = colors.HexColor("#15803d")
    VERMELHO    = colors.HexColor("#dc2626")
    BORDA       = colors.HexColor("#e2e8f0")
    TEXTO_LIGHT = colors.HexColor("#64748b")

    title_style = ParagraphStyle("title", parent=styles["Normal"], fontSize=18,
                                  fontName="Helvetica-Bold", textColor=AZUL,
                                  spaceAfter=4, alignment=TA_CENTER)
    sub_style   = ParagraphStyle("sub", parent=styles["Normal"], fontSize=11,
                                  textColor=TEXTO_LIGHT, alignment=TA_CENTER, spaceAfter=12)
    label_style = ParagraphStyle("label", parent=styles["Normal"], fontSize=9,
                                  fontName="Helvetica-Bold", textColor=colors.HexColor("#475569"))
    value_style = ParagraphStyle("value", parent=styles["Normal"], fontSize=10)
    cell_center = ParagraphStyle("cc", parent=styles["Normal"], fontSize=9, alignment=TA_CENTER)
    disc_style  = ParagraphStyle("disc", parent=styles["Normal"], fontSize=9, fontName="Helvetica-Bold")
    header_cell = ParagraphStyle("hc", parent=styles["Normal"], fontSize=9,
                                  fontName="Helvetica-Bold", textColor=colors.white, alignment=TA_CENTER)
    footer_style = ParagraphStyle("footer", parent=styles["Normal"], fontSize=8,
                                   textColor=colors.HexColor("#94a3b8"), alignment=TA_CENTER)

    elements = []

    escola_nome = escola.nome if escola else "Sistema ATLAS"
    elements.append(Paragraph(escola_nome.upper(), title_style))
    elements.append(Paragraph("BOLETIM ESCOLAR", sub_style))
    elements.append(HRFlowable(width="100%", thickness=2, color=AZUL))
    elements.append(Spacer(1, 0.4*cm))

    turma_nome = aluno.turma.nome if aluno.turma else "—"
    info_data = [
        [Paragraph("ALUNO:", label_style),     Paragraph(aluno.usuario.nome if aluno.usuario else "—", value_style),
         Paragraph("MATRÍCULA:", label_style), Paragraph(aluno.matricula or "—", value_style)],
        [Paragraph("TURMA:", label_style),     Paragraph(turma_nome, value_style),
         Paragraph("ANO LETIVO:", label_style), Paragraph(str(ano_letivo), value_style)],
    ]
    info_table = Table(info_data, colWidths=[3*cm, 7*cm, 3*cm, 4*cm])
    info_table.setStyle(TableStyle([
        ("ROWBACKGROUNDS", (0, 0), (-1, -1), [CINZA, colors.white]),
        ("GRID",           (0, 0), (-1, -1), 0.5, BORDA),
        ("VALIGN",         (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING",     (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING",  (0, 0), (-1, -1), 6),
        ("LEFTPADDING",    (0, 0), (-1, -1), 8),
    ]))
    elements.append(info_table)
    elements.append(Spacer(1, 0.5*cm))

    header_row = [
        Paragraph("DISCIPLINA",   header_cell),
        Paragraph("1° BIM",       header_cell),
        Paragraph("2° BIM",       header_cell),
        Paragraph("3° BIM",       header_cell),
        Paragraph("4° BIM",       header_cell),
        Paragraph("MÉDIA FINAL",  header_cell),
        Paragraph("SITUAÇÃO",     header_cell),
    ]
    table_data = [header_row]

    for disc_nome, bimestres in sorted(disciplinas.items()):
        medias = [bimestres[b].media for b in [1, 2, 3, 4]
                  if b in bimestres and bimestres[b].media is not None]
        media_final = round(sum(medias) / len(medias), 1) if medias else None
        aprovado = media_final is not None and media_final >= 6.0

        def _cell(b, _bim=bimestres):
            if b not in _bim or _bim[b].media is None:
                return Paragraph("—", cell_center)
            m = _bim[b].media
            cor = VERDE if m >= 6 else VERMELHO
            s = ParagraphStyle(f"m{b}", parent=cell_center, textColor=cor, fontName="Helvetica-Bold")
            return Paragraph(f"{m:.1f}", s)

        sit_color = VERDE if aprovado else VERMELHO
        sit_s  = ParagraphStyle("sit",  parent=cell_center, textColor=sit_color, fontName="Helvetica-Bold")
        mf_s   = ParagraphStyle("mf",   parent=cell_center, textColor=sit_color, fontName="Helvetica-Bold")

        table_data.append([
            Paragraph(disc_nome, disc_style),
            _cell(1), _cell(2), _cell(3), _cell(4),
            Paragraph(f"{media_final:.1f}" if media_final is not None else "—", mf_s),
            Paragraph("APROVADO" if aprovado else "RECUPERAÇÃO", sit_s),
        ])

    grades_table = Table(table_data, colWidths=[5*cm, 1.8*cm, 1.8*cm, 1.8*cm, 1.8*cm, 2.5*cm, 3*cm],
                         repeatRows=1)
    grades_table.setStyle(TableStyle([
        ("BACKGROUND",     (0, 0), (-1, 0),  AZUL),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, CINZA]),
        ("GRID",           (0, 0), (-1, -1), 0.5, BORDA),
        ("VALIGN",         (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING",     (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING",  (0, 0), (-1, -1), 6),
        ("LEFTPADDING",    (0, 0), (-1, -1), 6),
        ("RIGHTPADDING",   (0, 0), (-1, -1), 6),
        ("ALIGN",          (1, 0), (-1, -1), "CENTER"),
    ]))
    elements.append(grades_table)
    elements.append(Spacer(1, 0.5*cm))

    if freq_pct is not None:
        fc = VERDE if freq_pct >= 75 else VERMELHO
        freq_s = ParagraphStyle("freq", parent=styles["Normal"], fontSize=10, textColor=fc, fontName="Helvetica-Bold")
        freq_l = ParagraphStyle("freql", parent=styles["Normal"], fontSize=10)
        obs = "Regular" if freq_pct >= 75 else "Atenção: abaixo de 75%"
        freq_row = [[
            Paragraph("FREQUÊNCIA GERAL:", freq_l),
            Paragraph(f"{freq_pct}%  — {obs}", freq_s),
        ]]
        freq_table = Table(freq_row, colWidths=[5*cm, 12.7*cm])
        freq_table.setStyle(TableStyle([
            ("BACKGROUND",    (0, 0), (-1, -1), CINZA),
            ("GRID",          (0, 0), (-1, -1), 0.5, BORDA),
            ("VALIGN",        (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING",    (0, 0), (-1, -1), 8),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ("LEFTPADDING",   (0, 0), (-1, -1), 8),
        ]))
        elements.append(freq_table)
        elements.append(Spacer(1, 0.3*cm))

    elements.append(HRFlowable(width="100%", thickness=0.5, color=BORDA))
    elements.append(Spacer(1, 0.2*cm))
    data_geracao = datetime.now().strftime("%d/%m/%Y às %H:%M")
    elements.append(Paragraph(f"Documento gerado em {data_geracao} pelo Sistema ATLAS 2.0", footer_style))

    doc.build(elements)
    buffer.seek(0)

    nome_arquivo = f"boletim_{aluno.matricula}_{ano_letivo}.pdf"
    return StreamingResponse(
        buffer,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={nome_arquivo}"},
    )
