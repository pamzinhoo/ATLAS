from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from typing import List, Optional
import io
from xml.sax.saxutils import escape as _xesc
from database import get_db
from models.models import Nota, Aluno, Disciplina, Auditoria, Responsavel, Usuario, Frequencia
from schemas.schemas import NotaCreate, NotaOut, NotaUpdate
from services import notas_service
from services.notificacoes import criar_notificacao
from services import alertas
import logging
from utils.security import block_support_mode, get_current_user, require_perfil
from utils.export import XLSX_MEDIA_TYPE, build_xlsx

router = APIRouter(tags=["Notas"])


def _ensure_aluno_escola(db: Session, aluno_id: int, current_user: Usuario) -> Aluno:
    """V-03: resolve aluno e valida que pertence à escola do usuário."""
    aluno = db.query(Aluno).filter(Aluno.id == aluno_id).first()
    if not aluno:
        raise HTTPException(404, "Aluno não encontrado")
    if current_user.perfil.value == "admin":
        raise HTTPException(403, "Acesso negado para este perfil")
    if current_user.perfil.value not in {"aluno", "responsavel"}:
        if not current_user.escola_id:
            raise HTTPException(403, "Usuario sem escola vinculada")
        escola_id = aluno.usuario.escola_id if aluno.usuario else None
        if escola_id != current_user.escola_id:
            raise HTTPException(403, "Acesso negado: aluno de outra escola")
    return aluno


def _ensure_boletim_access(db: Session, aluno: Aluno, current_user: Usuario):
    perfil = current_user.perfil.value
    if perfil == "aluno":
        if not current_user.aluno or current_user.aluno.id != aluno.id:
            raise HTTPException(403, "Sem permissao")
        return
    if perfil == "responsavel":
        if not current_user.responsavel or current_user.responsavel.aluno_id != aluno.id:
            raise HTTPException(403, "Sem permissao")
        return
    if perfil == "professor":
        if not current_user.professor or not aluno.turma_id:
            raise HTTPException(403, "Sem permissao")
        vinculo = db.query(Disciplina).filter(
            Disciplina.turma_id == aluno.turma_id,
            Disciplina.professor_id == current_user.professor.id,
        ).first()
        if not vinculo:
            raise HTTPException(403, "Sem permissao")
        return
    if perfil in ("coordenador", "diretor"):
        escola_id = aluno.usuario.escola_id if aluno.usuario else None
        if not current_user.escola_id or escola_id != current_user.escola_id:
            raise HTTPException(403, "Sem permissao")
        return
    raise HTTPException(403, "Sem permissao")


def _professor_disciplina_ids(current_user: Usuario) -> list[int]:
    if current_user.perfil.value != "professor" or not current_user.professor:
        return []
    return [d.id for d in current_user.professor.disciplinas if d.ativo]


def _ensure_professor_disciplina(current_user: Usuario, disciplina_id: int):
    if current_user.perfil.value != "professor":
        return
    if disciplina_id not in _professor_disciplina_ids(current_user):
        raise HTTPException(403, "Sem permissao para esta disciplina")


def _notificar_nota(db: Session, aluno: Aluno, disciplina_nome: str, bimestre: int):
    """Avisa o aluno e seus responsaveis que uma nota foi lancada/atualizada."""
    if not aluno.usuario_id:
        return
    criar_notificacao(
        db,
        usuario_id=aluno.usuario_id,
        titulo="Nota lançada",
        mensagem=f"{disciplina_nome} - {bimestre}° bimestre foi atualizado.",
        tipo="nota",
        link="#notas",
    )
    for resp in aluno.responsaveis:
        if resp.usuario_id:
            criar_notificacao(
                db,
                usuario_id=resp.usuario_id,
                titulo="Nota lançada",
                mensagem=f"{disciplina_nome} - {bimestre}° bimestre foi atualizado.",
                tipo="nota",
                link="#notas",
            )


def _alertar_nota(db: Session, aluno: Aluno, disciplina_id: int, disciplina, bimestre: int, media):
    """Alerta o responsavel quando a media do bimestre fica abaixo de 6."""
    try:
        with db.begin_nested():
            alertas.alertar_nota_baixa(
                db, aluno, disciplina_id, disciplina.nome if disciplina else "Disciplina", bimestre, media,
            )
    except Exception:
        logging.getLogger("atlas.alertas").warning("alertas.falha_nota", exc_info=True)


def _ensure_disciplina_do_aluno(db: Session, aluno: Aluno, disciplina_id: int):
    disciplina = db.query(Disciplina).filter(Disciplina.id == disciplina_id).first()
    if not disciplina:
        raise HTTPException(404, "Disciplina nao encontrada")
    if aluno.turma_id and disciplina.turma_id != aluno.turma_id:
        raise HTTPException(403, "Disciplina nao pertence a turma do aluno")
    return disciplina


def _restringir_turma_atual(q, aluno: Optional[Aluno]):
    """Restringe as notas as disciplinas da turma atual do aluno.

    Sem isso, notas antigas de uma disciplina vinculada a uma turma anterior
    continuam aparecendo depois que o aluno e movido de turma.
    """
    if aluno and aluno.turma_id:
        q = q.join(Disciplina, Nota.disciplina_id == Disciplina.id).filter(
            Disciplina.turma_id == aluno.turma_id
        )
    return q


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
        q = _restringir_turma_atual(q, current_user.aluno)
    elif current_user.perfil.value == "responsavel":
        if not current_user.responsavel or not current_user.responsavel.aluno_id:
            return []
        q = q.filter(Nota.aluno_id == current_user.responsavel.aluno_id)
        q = _restringir_turma_atual(q, current_user.responsavel.aluno)
    elif current_user.perfil.value == "professor":
        disc_ids = _professor_disciplina_ids(current_user)
        if not disc_ids:
            return []
        q = q.filter(Nota.disciplina_id.in_(disc_ids))
        if aluno_id:
            aluno = _ensure_aluno_escola(db, aluno_id, current_user)
            _ensure_boletim_access(db, aluno, current_user)
            q = q.filter(Nota.aluno_id == aluno_id)
            q = _restringir_turma_atual(q, aluno)
    else:
        if aluno_id:
            # V-03: valida escola antes de filtrar por aluno específico
            aluno = _ensure_aluno_escola(db, aluno_id, current_user)
            q = q.filter(Nota.aluno_id == aluno_id)
            q = _restringir_turma_atual(q, aluno)
        elif current_user.perfil.value in {"coordenador", "diretor"}:
            if not current_user.escola_id:
                raise HTTPException(403, "Usuario sem escola vinculada")
            # sem aluno_id: restringe à escola do profissional
            q = q.join(Aluno, Nota.aluno_id == Aluno.id).join(
                Usuario, Aluno.usuario_id == Usuario.id
            ).filter(Usuario.escola_id == current_user.escola_id)
        else:
            raise HTTPException(403, "Acesso negado para este perfil")
    if disciplina_id:
        _ensure_professor_disciplina(current_user, disciplina_id)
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
    current_user: Usuario = Depends(require_perfil("professor", "coordenador", "diretor")),
    _: Usuario = Depends(block_support_mode),
):
    # V-03: valida que o aluno pertence à escola do profissional
    aluno = _ensure_aluno_escola(db, body.aluno_id, current_user)
    _ensure_boletim_access(db, aluno, current_user)
    _ensure_disciplina_do_aluno(db, aluno, body.disciplina_id)
    _ensure_professor_disciplina(current_user, body.disciplina_id)

    existing = db.query(Nota).filter(
        Nota.aluno_id == body.aluno_id,
        Nota.disciplina_id == body.disciplina_id,
        Nota.bimestre == body.bimestre,
        Nota.ano_letivo == body.ano_letivo,
    ).first()
    if existing:
        raise HTTPException(400, "Nota já lançada para este bimestre. Use PUT para atualizar.")

    nota = Nota(**body.model_dump())
    db.add(nota)
    db.flush()
    log = Auditoria(usuario_id=current_user.id, acao="lancar_nota",
                    tabela_afetada="notas", dados_novos=body.model_dump())
    db.add(log)
    notas_service.recalcular_media(db, body.aluno_id, body.disciplina_id, body.bimestre, body.ano_letivo)
    disciplina = db.query(Disciplina).filter(Disciplina.id == body.disciplina_id).first()
    _notificar_nota(db, aluno, disciplina.nome if disciplina else "Disciplina", body.bimestre)
    _alertar_nota(db, aluno, body.disciplina_id, disciplina, body.bimestre, nota.media)
    db.commit()
    db.refresh(nota)
    return nota


@router.put("/{nota_id}", response_model=NotaOut)
def update_nota(
    nota_id: int,
    body: NotaUpdate,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("professor", "coordenador", "diretor")),
    _: Usuario = Depends(block_support_mode),
):
    nota = db.query(Nota).filter(Nota.id == nota_id).first()
    if not nota:
        raise HTTPException(404, "Nota não encontrada")
    # V-03: valida escola ao editar
    aluno = _ensure_aluno_escola(db, nota.aluno_id, current_user)
    _ensure_boletim_access(db, aluno, current_user)
    _ensure_disciplina_do_aluno(db, aluno, nota.disciplina_id)
    _ensure_professor_disciplina(current_user, nota.disciplina_id)
    dados_anteriores = {
        "nota_1": nota.nota_1, "nota_2": nota.nota_2,
        "nota_recuperacao": nota.nota_recuperacao, "nota_recuperacao_2": nota.nota_recuperacao_2,
    }
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(nota, k, v)
    log = Auditoria(usuario_id=current_user.id, acao="editar_nota",
                    tabela_afetada="notas", registro_id=nota_id,
                    dados_anteriores=dados_anteriores, dados_novos=body.model_dump())
    db.add(log)
    notas_service.recalcular_media(db, nota.aluno_id, nota.disciplina_id, nota.bimestre, nota.ano_letivo)
    disciplina = db.query(Disciplina).filter(Disciplina.id == nota.disciplina_id).first()
    _notificar_nota(db, aluno, disciplina.nome if disciplina else "Disciplina", nota.bimestre)
    _alertar_nota(db, aluno, nota.disciplina_id, disciplina, nota.bimestre, nota.media)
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
    _ensure_boletim_access(db, aluno, current_user)
    notas_q = db.query(Nota).filter(Nota.aluno_id == aluno_id, Nota.ano_letivo == ano_letivo)
    notas = _restringir_turma_atual(notas_q, aluno).all()
    resultado = {}
    for nota in notas:
        disc_nome = nota.disciplina.nome if nota.disciplina else str(nota.disciplina_id)
        if disc_nome not in resultado:
            resultado[disc_nome] = {}
        resultado[disc_nome][f"bimestre_{nota.bimestre}"] = {
            "nota_1": nota.nota_1, "nota_2": nota.nota_2,
            "recuperacao": nota.nota_recuperacao, "recuperacao_2": nota.nota_recuperacao_2,
            "media": nota.media,
        }
    return {
        "aluno": aluno.usuario.nome if aluno.usuario else "",
        "matricula": aluno.matricula,
        "turma": aluno.turma.nome if aluno.turma else "",
        "ano_letivo": ano_letivo,
        "disciplinas": resultado,
    }


def _build_boletim_dados(db: Session, current_user: Usuario, aluno_id: int, ano_letivo: int):
    """Busca/autoriza e agrega os dados do boletim de um aluno.

    Compartilhado pelos endpoints de PDF e XLSX para evitar duplicar a
    query e as checagens de acesso (`_ensure_boletim_access`).
    """
    aluno = db.query(Aluno).filter(Aluno.id == aluno_id).first()
    if not aluno:
        raise HTTPException(404, "Aluno não encontrado")

    _ensure_boletim_access(db, aluno, current_user)

    notas_q = db.query(Nota).filter(Nota.aluno_id == aluno_id, Nota.ano_letivo == ano_letivo)
    notas = _restringir_turma_atual(notas_q, aluno).all()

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

    return aluno, disciplinas, freq_pct, escola


@router.get("/boletim/{aluno_id}/pdf")
def get_boletim_pdf(
    aluno_id: int,
    ano_letivo: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    from reportlab.lib.pagesizes import A4
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, HRFlowable
    from reportlab.lib.units import cm
    from reportlab.lib.enums import TA_CENTER
    from datetime import datetime

    aluno, disciplinas, freq_pct, escola = _build_boletim_dados(db, current_user, aluno_id, ano_letivo)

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

    escola_nome = _xesc(escola.nome if escola else "Sistema ATLAS")
    elements.append(Paragraph(escola_nome.upper(), title_style))
    elements.append(Paragraph("BOLETIM ESCOLAR", sub_style))
    elements.append(HRFlowable(width="100%", thickness=2, color=AZUL))
    elements.append(Spacer(1, 0.4*cm))

    turma_nome = _xesc(aluno.turma.nome if aluno.turma else "—")
    aluno_nome = _xesc(aluno.usuario.nome if aluno.usuario else "—")
    matricula = _xesc(aluno.matricula or "—")
    info_data = [
        [Paragraph("ALUNO:", label_style),     Paragraph(aluno_nome, value_style),
         Paragraph("MATRÍCULA:", label_style), Paragraph(matricula, value_style)],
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
            Paragraph(_xesc(disc_nome), disc_style),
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


@router.get("/boletim/{aluno_id}/xlsx")
def get_boletim_xlsx(
    aluno_id: int,
    ano_letivo: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    aluno, disciplinas, freq_pct, escola = _build_boletim_dados(db, current_user, aluno_id, ano_letivo)

    headers = [
        "Disciplina", "1° Bim", "2° Bim", "3° Bim", "4° Bim",
        "Média Final", "Situação",
    ]
    rows = []
    for disc_nome, bimestres in sorted(disciplinas.items()):
        medias = [bimestres[b].media for b in [1, 2, 3, 4]
                  if b in bimestres and bimestres[b].media is not None]
        media_final = round(sum(medias) / len(medias), 1) if medias else None
        aprovado = media_final is not None and media_final >= 6.0

        def _valor(b, _bim=bimestres):
            if b not in _bim or _bim[b].media is None:
                return None
            return _bim[b].media

        rows.append([
            disc_nome,
            _valor(1), _valor(2), _valor(3), _valor(4),
            media_final,
            ("APROVADO" if aprovado else "RECUPERAÇÃO") if media_final is not None else "—",
        ])

    if freq_pct is not None:
        rows.append([])
        rows.append(["Frequência Geral", f"{freq_pct}%"])

    content = build_xlsx(headers, rows, sheet_name="Boletim")

    nome_arquivo = f"boletim_{aluno.matricula}_{ano_letivo}.xlsx"
    return StreamingResponse(
        io.BytesIO(content),
        media_type=XLSX_MEDIA_TYPE,
        headers={"Content-Disposition": f"attachment; filename={nome_arquivo}"},
    )
