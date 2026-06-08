from datetime import datetime
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    HRFlowable,
    KeepTogether,
    ListFlowable,
    ListItem,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "ATLAS_PITCH_VENDAS.md"
OUT = ROOT / "ATLAS_PITCH_VENDAS.pdf"

AZUL = colors.HexColor("#1A3557")
AZUL_MEDIO = colors.HexColor("#3D5F97")
AZUL_CLARO = colors.HexColor("#EAF2FF")
TEXTO = colors.HexColor("#1F2937")
CINZA = colors.HexColor("#64748B")
BORDA = colors.HexColor("#CBD5E1")
FUNDO = colors.HexColor("#F8FAFC")
VERDE = colors.HexColor("#15803D")


def make_styles():
    base = getSampleStyleSheet()
    return {
        "cover_kicker": ParagraphStyle(
            "CoverKicker",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=10,
            leading=12,
            alignment=TA_CENTER,
            textColor=colors.white,
            spaceAfter=10,
        ),
        "cover_title": ParagraphStyle(
            "CoverTitle",
            parent=base["Title"],
            fontName="Helvetica-Bold",
            fontSize=25,
            leading=30,
            alignment=TA_CENTER,
            textColor=colors.white,
            spaceAfter=8,
        ),
        "cover_subtitle": ParagraphStyle(
            "CoverSubtitle",
            parent=base["Normal"],
            fontSize=11,
            leading=15,
            alignment=TA_CENTER,
            textColor=colors.white,
            spaceAfter=18,
        ),
        "cover_badge": ParagraphStyle(
            "CoverBadge",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=9,
            leading=12,
            alignment=TA_CENTER,
            textColor=AZUL,
        ),
        "h1": ParagraphStyle(
            "H1",
            parent=base["Heading1"],
            fontName="Helvetica-Bold",
            fontSize=16,
            leading=20,
            textColor=AZUL,
            spaceBefore=10,
            spaceAfter=6,
        ),
        "h2": ParagraphStyle(
            "H2",
            parent=base["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=12,
            leading=15,
            textColor=AZUL_MEDIO,
            spaceBefore=7,
            spaceAfter=4,
        ),
        "body": ParagraphStyle(
            "Body",
            parent=base["BodyText"],
            fontSize=9.3,
            leading=13.2,
            textColor=TEXTO,
            spaceAfter=5,
        ),
        "bullet": ParagraphStyle(
            "Bullet",
            parent=base["BodyText"],
            fontSize=9.1,
            leading=12.4,
            textColor=TEXTO,
        ),
        "quote": ParagraphStyle(
            "Quote",
            parent=base["BodyText"],
            fontName="Helvetica-Bold",
            fontSize=11,
            leading=15,
            textColor=AZUL,
            alignment=TA_CENTER,
            spaceAfter=2,
        ),
        "small": ParagraphStyle(
            "Small",
            parent=base["Normal"],
            fontSize=8,
            leading=10,
            textColor=CINZA,
        ),
        "table_header": ParagraphStyle(
            "TableHeader",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8.2,
            leading=10,
            textColor=colors.white,
        ),
        "table_cell": ParagraphStyle(
            "TableCell",
            parent=base["Normal"],
            fontSize=8.1,
            leading=10.3,
            textColor=TEXTO,
        ),
    }


S = make_styles()


def p(text, style="body"):
    return Paragraph(format_inline(text), S[style])


def format_inline(text: str) -> str:
    safe = (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )
    return safe.replace("**", "<b>", 1).replace("**", "</b>", 1) if safe.count("**") >= 2 else safe


def format_bold_pairs(text: str) -> str:
    safe = (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )
    parts = safe.split("**")
    if len(parts) < 3:
        return safe
    out = []
    bold = False
    for part in parts:
        if bold:
            out.append(f"<b>{part}</b>")
        else:
            out.append(part)
        bold = not bold
    return "".join(out)


def paragraph(text, style="body"):
    return Paragraph(format_bold_pairs(text), S[style])


def bullets(items):
    return ListFlowable(
        [ListItem(paragraph(item, "bullet"), leftIndent=10) for item in items],
        bulletType="bullet",
        start="circle",
        leftIndent=16,
        bulletColor=AZUL_MEDIO,
        bulletFontName="Helvetica",
        bulletFontSize=7,
    )


def badge_row(items):
    row = [[Paragraph(item, S["cover_badge"]) for item in items]]
    table = Table(row, colWidths=[5.1 * cm, 5.1 * cm, 5.1 * cm])
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.white),
                ("BOX", (0, 0), (-1, -1), 0.8, colors.white),
                ("INNERGRID", (0, 0), (-1, -1), 0.8, colors.white),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    return table


def matrix_table():
    rows = [
        ("Academico", "Notas, frequencia, tarefas, diario, boletim e cronograma."),
        ("Comunicacao", "Avisos, comunicados, notificacoes, mural e chat por turma."),
        ("Servicos", "Biblioteca, documentos, reunioes, laboratorios e cantina."),
        ("Inteligencia", "Ranking, conquistas, analytics de risco e desempenho."),
        ("Experiencia", "PWA, mobile, offline, push, acessibilidade e VLibras."),
        ("Governanca", "Perfis, auditoria, LGPD, politicas e seguranca de acesso."),
    ]
    data = [
        [Paragraph("Frente", S["table_header"]), Paragraph("Valor entregue", S["table_header"])]
    ]
    for title, desc in rows:
        data.append([Paragraph(title, S["table_cell"]), Paragraph(desc, S["table_cell"])])
    table = Table(data, colWidths=[4.1 * cm, 11.7 * cm], repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), AZUL),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, FUNDO]),
                ("GRID", (0, 0), (-1, -1), 0.45, BORDA),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    return table


def ods_table():
    rows = [
        ("ODS 4", "Educacao de Qualidade", "Notas, frequencia, tarefas, aprendizagem e acompanhamento."),
        ("ODS 3", "Saude e Bem-Estar", "Canal de acolhimento psicologico e suporte ao estudante."),
        ("ODS 9", "Inovacao e Infraestrutura", "Digitalizacao de servicos, PWA e infraestrutura escolar digital."),
        ("ODS 10", "Reducao das Desigualdades", "Acessibilidade, VLibras e ampliacao do acesso a informacoes."),
        ("ODS 16", "Instituicoes Eficazes", "Auditoria, controle de acesso, privacidade e governanca."),
        ("ODS 17", "Parcerias", "Conexao entre escola, familia, equipe pedagogica e gestao."),
    ]
    data = [[
        Paragraph("ODS", S["table_header"]),
        Paragraph("Nome", S["table_header"]),
        Paragraph("Conexao com o ATLAS", S["table_header"]),
    ]]
    for sigla, nome, desc in rows:
        data.append([
            Paragraph(sigla, S["table_cell"]),
            Paragraph(nome, S["table_cell"]),
            Paragraph(desc, S["table_cell"]),
        ])
    table = Table(data, colWidths=[1.9 * cm, 4.8 * cm, 9.1 * cm], repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), VERDE),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, FUNDO]),
                ("GRID", (0, 0), (-1, -1), 0.45, BORDA),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    return table


def section_from_markdown(lines):
    story = []
    bullets_buffer = []

    def flush_bullets():
        nonlocal bullets_buffer
        if bullets_buffer:
            story.append(bullets(bullets_buffer))
            story.append(Spacer(1, 0.08 * cm))
            bullets_buffer = []

    for raw in lines:
        line = raw.strip()
        if not line:
            flush_bullets()
            continue
        if line.startswith("### "):
            flush_bullets()
            story.append(paragraph(line[4:], "h2"))
            continue
        if line.startswith("## "):
            flush_bullets()
            story.append(paragraph(line[3:], "h1"))
            continue
        if line.startswith("> "):
            flush_bullets()
            story.append(Spacer(1, 0.1 * cm))
            story.append(paragraph(line[2:], "quote"))
            story.append(Spacer(1, 0.1 * cm))
            continue
        if line.startswith("- "):
            bullets_buffer.append(line[2:])
            continue
        if line[:2].isdigit() and line[1:3] == ". ":
            bullets_buffer.append(line[3:])
            continue
        flush_bullets()
        story.append(paragraph(line))
    flush_bullets()
    return story


def read_source_sections():
    lines = SOURCE.read_text(encoding="utf-8").splitlines()
    return section_from_markdown(lines[1:])


def cover():
    items = [
        Spacer(1, 2.3 * cm),
        Table(
            [[Paragraph("PITCH COMERCIAL", S["cover_kicker"])]],
            colWidths=[16.2 * cm],
            style=TableStyle([("BACKGROUND", (0, 0), (-1, -1), AZUL_MEDIO), ("BOX", (0, 0), (-1, -1), 0, AZUL_MEDIO), ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7)]),
        ),
        Spacer(1, 0.45 * cm),
        Paragraph("ATLAS", S["cover_title"]),
        Paragraph("Ambiente Tecnologico de Logistica Academica e Servicos", S["cover_subtitle"]),
        Spacer(1, 0.2 * cm),
        Table(
            [[Paragraph("Plataforma escolar integrada para operacao, relacionamento e inteligencia pedagogica.", S["cover_subtitle"])]],
            colWidths=[15.8 * cm],
            style=TableStyle([
                ("BACKGROUND", (0, 0), (-1, -1), colors.Color(1, 1, 1, alpha=0.12)),
                ("BOX", (0, 0), (-1, -1), 0.6, colors.white),
                ("TOPPADDING", (0, 0), (-1, -1), 10),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
                ("LEFTPADDING", (0, 0), (-1, -1), 12),
                ("RIGHTPADDING", (0, 0), (-1, -1), 12),
            ]),
        ),
        Spacer(1, 0.8 * cm),
        badge_row(["Notas e Frequencia", "Comunicacao Escolar", "Analytics Pedagogico"]),
        Spacer(1, 0.2 * cm),
        badge_row(["Servicos Digitais", "PWA e Offline", "LGPD e Governanca"]),
        Spacer(1, 1.2 * cm),
        Paragraph(f"Documento gerado em {datetime.now().strftime('%d/%m/%Y %H:%M')}", S["cover_subtitle"]),
        PageBreak(),
    ]
    return items


def intro_panel():
    card = Table(
        [[Paragraph("Visao executiva", S["table_header"])],
         [Paragraph(
            "O ATLAS centraliza a rotina da escola em um unico ambiente digital. "
            "Ele integra gestao academica, comunicacao, servicos escolares, analytics pedagogico, "
            "acessibilidade, governanca e relacionamento entre escola e familia.",
            S["table_cell"],
         )]],
        colWidths=[16.2 * cm],
    )
    card.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), AZUL),
                ("BACKGROUND", (0, 1), (-1, -1), AZUL_CLARO),
                ("GRID", (0, 0), (-1, -1), 0.4, BORDA),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    return [
        paragraph("Resumo de valor", "h1"),
        card,
        Spacer(1, 0.25 * cm),
        matrix_table(),
        Spacer(1, 0.25 * cm),
        paragraph(
            "Observacao: os ODS apresentados neste documento sao uma leitura analitica das funcionalidades presentes no projeto, e nao uma declaracao formal ja embutida no codigo.",
            "small",
        ),
        Spacer(1, 0.15 * cm),
        HRFlowable(width="100%", thickness=1.2, color=BORDA),
        Spacer(1, 0.12 * cm),
    ]


def header_footer(canvas, doc):
    canvas.saveState()
    width, height = A4
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(CINZA)
    canvas.drawString(2 * cm, 1.1 * cm, "ATLAS - Pitch de Vendas")
    canvas.drawRightString(width - 2 * cm, 1.1 * cm, f"Pagina {doc.page}")
    canvas.setStrokeColor(BORDA)
    canvas.line(2 * cm, 1.45 * cm, width - 2 * cm, 1.45 * cm)
    canvas.restoreState()


def first_page(canvas, doc):
    canvas.saveState()
    width, height = A4
    canvas.setFillColor(AZUL)
    canvas.rect(0, 0, width, height, fill=1, stroke=0)
    canvas.setFillColor(colors.Color(1, 1, 1, alpha=0.08))
    canvas.circle(width - 2.2 * cm, height - 3 * cm, 2.5 * cm, fill=1, stroke=0)
    canvas.circle(3 * cm, 3 * cm, 2.1 * cm, fill=1, stroke=0)
    canvas.restoreState()


def build():
    story = []
    story.extend(cover())
    story.extend(intro_panel())
    story.extend(read_source_sections())
    story.append(PageBreak())
    story.append(paragraph("ODS em sintese", "h1"))
    story.append(ods_table())
    story.append(Spacer(1, 0.2 * cm))
    story.append(paragraph(
        "Leitura comercial recomendada: o ATLAS se posiciona principalmente em Educacao de Qualidade, com extensoes relevantes em saude, inovacao, acessibilidade, governanca e cooperacao entre escola e familia.",
        "body",
    ))

    doc = SimpleDocTemplate(
        str(OUT),
        pagesize=A4,
        leftMargin=2 * cm,
        rightMargin=2 * cm,
        topMargin=1.8 * cm,
        bottomMargin=2 * cm,
        title="ATLAS - Pitch de Vendas",
        author="Codex",
    )
    doc.build(story, onFirstPage=first_page, onLaterPages=header_footer)
    return OUT


if __name__ == "__main__":
    path = build()
    print(path)
