from datetime import datetime
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    HRFlowable,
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
OUT = ROOT / "ATLAS_funcionalidades_por_perfil.pdf"

AZUL = colors.HexColor("#1E40AF")
AZUL_ESCURO = colors.HexColor("#0F172A")
AZUL_CLARO = colors.HexColor("#DBEAFE")
CINZA = colors.HexColor("#475569")
CINZA_CLARO = colors.HexColor("#F8FAFC")
BORDA = colors.HexColor("#CBD5E1")
VERDE = colors.HexColor("#15803D")


def make_styles():
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "AtlasTitle",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=22,
            leading=27,
            textColor=AZUL_ESCURO,
            alignment=TA_CENTER,
            spaceAfter=8,
        ),
        "subtitle": ParagraphStyle(
            "AtlasSubtitle",
            parent=base["Normal"],
            fontSize=10,
            leading=14,
            textColor=CINZA,
            alignment=TA_CENTER,
            spaceAfter=18,
        ),
        "h1": ParagraphStyle(
            "AtlasH1",
            parent=base["Heading1"],
            fontName="Helvetica-Bold",
            fontSize=15,
            leading=19,
            textColor=AZUL,
            spaceBefore=12,
            spaceAfter=7,
        ),
        "h2": ParagraphStyle(
            "AtlasH2",
            parent=base["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=11.5,
            leading=15,
            textColor=AZUL_ESCURO,
            spaceBefore=9,
            spaceAfter=5,
        ),
        "body": ParagraphStyle(
            "AtlasBody",
            parent=base["Normal"],
            fontSize=9.2,
            leading=13,
            textColor=colors.HexColor("#1F2937"),
            spaceAfter=5,
        ),
        "small": ParagraphStyle(
            "AtlasSmall",
            parent=base["Normal"],
            fontSize=8,
            leading=11,
            textColor=CINZA,
            spaceAfter=3,
        ),
        "bullet": ParagraphStyle(
            "AtlasBullet",
            parent=base["Normal"],
            fontSize=8.8,
            leading=12,
            leftIndent=0,
            textColor=colors.HexColor("#1F2937"),
        ),
        "table_header": ParagraphStyle(
            "AtlasTableHeader",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8.2,
            leading=10,
            textColor=colors.white,
        ),
        "table_cell": ParagraphStyle(
            "AtlasTableCell",
            parent=base["Normal"],
            fontSize=8,
            leading=10.5,
            textColor=colors.HexColor("#1F2937"),
        ),
    }


S = make_styles()


def p(text, style="body"):
    return Paragraph(text, S[style])


def bullets(items):
    return ListFlowable(
        [ListItem(p(item, "bullet"), leftIndent=12) for item in items],
        bulletType="bullet",
        start="circle",
        leftIndent=14,
        bulletFontName="Helvetica",
        bulletFontSize=7,
        bulletColor=AZUL,
    )


def access_table(rows):
    data = [
        [p("Modulo", "table_header"), p("Quem acessa", "table_header"), p("O que faz", "table_header")]
    ]
    for modulo, acesso, acao in rows:
        data.append([p(modulo, "table_cell"), p(acesso, "table_cell"), p(acao, "table_cell")])
    table = Table(data, colWidths=[3.2 * cm, 4.2 * cm, 9.4 * cm], repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), AZUL),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, CINZA_CLARO]),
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


COMMON_ROWS = [
    ("Login e cadastro", "Todos os usuarios", "Entrar com e-mail/senha, criar conta, usar login Google quando configurado, renovar sessao e sair com seguranca."),
    ("Perfil e conta", "Todos os usuarios", "Consultar dados do usuario logado, perfil de acesso, escola vinculada e configuracoes visuais/acessibilidade."),
    ("Avisos e notificacoes", "Todos os usuarios", "Receber comunicados e notificacoes de tarefas, reunioes e justificativas; marcar notificacoes como lidas."),
    ("Calendario escolar", "Todos os usuarios logados", "Visualizar eventos por mes. Professores, coordenadores, diretores e admins podem criar ou editar eventos; coordenacao/direcao/admin tambem removem."),
    ("ATLAS AI", "Alunos pelo menu; endpoint autenticado", "Conversar com o assistente virtual do ATLAS para apoio escolar e duvidas gerais."),
    ("Paginas institucionais", "Todos no frontend", "Acessar Sobre, Noticias, Plataformas, contatos, e-mail institucional e orientacoes de Wi-Fi quando disponiveis no menu."),
]


PROFILE_DATA = {
    "Admin": {
        "summary": "Perfil de administracao geral/desenvolvedor e, no backend escolar, tambem base para a administracao institucional. Tem acesso mais amplo a escolas, usuarios, auditoria, configuracoes do sistema e dados academicos.",
        "menu": [
            "Admin Geral: painel com indicadores de escolas, usuarios e acessos recentes.",
            "Escolas: cadastrar, editar, detalhar e ativar/desativar escolas.",
            "Usuarios: listar, filtrar, criar usuarios, redefinir senha, ativar/desativar e atribuir escola.",
            "Auditoria: consultar logs globais, especialmente de diretores e coordenadores.",
            "Sistema: ver contagens internas e executar reset de dados de teste.",
            "Log de Justificativas: acompanhar justificativas e apoiar a revisao quando permitido.",
        ],
        "features": [
            "Gerencia o cadastro multi-escola: nome, codigo, CNPJ, dominio de e-mail, plano, limite de alunos e status.",
            "Cria usuarios dos perfis diretor, coordenador, professor, aluno e responsavel, respeitando regras de dominio e escola.",
            "Reseta senhas, ativa/desativa usuarios e remove/atribui vinculo de usuario com escola.",
            "Acessa metricas administrativas, auditoria, usuarios da escola e dados academicos.",
            "Pode cadastrar alunos, professores, turmas e disciplinas em rotas administrativas.",
            "Pode criar, atualizar e excluir notas; registrar frequencia; criar justificativas e revisar justificativas.",
            "Pode gerenciar comunicados, documentos assinados, diario de classe, cronograma, laboratorios, biblioteca e ranking.",
            "Pode visualizar analytics de risco de reprovacao e desempenho por turma.",
        ],
        "limits": [
            "O perfil admin nao aparece nas listagens de usuarios comuns do painel DEV.",
            "A area de reunioes permite visualizar dados, mas a criacao de horario exige que o usuario possua perfil de professor vinculado.",
            "O reset de dados de teste e uma acao sensivel e deve ser usada apenas em ambiente controlado.",
        ],
    },
    "Aluno": {
        "summary": "Perfil focado no acompanhamento pessoal do estudante: notas, frequencia, tarefas, mural, ranking, documentos, biblioteca, cantina, calendario e recursos de apoio.",
        "menu": [
            "Avisos, Frequencia, Turmas, Recursos, Ranking, ATLAS AI, Calendario, Plataformas e Noticias.",
            "Em Turmas: Notas, Boletim, Tarefas e Mural.",
            "Em Recursos: Biblioteca, Cantina e Documentos.",
        ],
        "features": [
            "Consulta o painel pessoal com frequencia, notas, conquistas, tarefas pendentes e desempenho.",
            "Visualiza suas proprias notas e boletim; pode baixar boletim em PDF quando gerado pela rota de boletim.",
            "Consulta sua frequencia e historico de registros.",
            "Recebe e entrega tarefas com texto e/ou arquivo; acompanha nota, feedback e status de correcao.",
            "Visualiza mural da turma, comunicados, avisos e notificacoes.",
            "Consulta ranking da turma e conquistas atribuida ao seu desempenho.",
            "Consulta livros, acompanha seus emprestimos e pode solicitar emprestimo para si quando disponivel.",
            "Solicita documentos como declaracao de matricula, historico parcial e atestado de frequencia.",
            "Acompanha cantina/cardapio e uso de tickets ou creditos, conforme a regra de retirada presencial.",
            "Usa calendario escolar, paginas institucionais e ATLAS AI.",
        ],
        "limits": [
            "Nao cria notas, frequencia, comunicados, turmas, disciplinas ou eventos administrativos.",
            "So acessa dados vinculados ao proprio cadastro de aluno.",
            "Na area de documentos, solicita documentos, mas a assinatura fica com coordenacao/direcao/admin.",
        ],
    },
    "Responsavel": {
        "summary": "Perfil para acompanhar um aluno vinculado. Ve notas, frequencia, boletim, tarefas, documentos, comunicados, biblioteca/cantina e agenda reunioes com professores.",
        "menu": [
            "Avisos, Frequencia, Acompanhamento, Reunioes, Documentos, Comunicados e Recursos.",
            "Em Acompanhamento: Notas, Boletim, Justificativas e Tarefas.",
            "Em Recursos: Biblioteca e Cantina.",
        ],
        "features": [
            "Vincula-se ao aluno por codigo de responsavel e passa a acessar os dados do estudante correspondente.",
            "Consulta painel de acompanhamento com desempenho, frequencia, notas, conquistas e tarefas do aluno.",
            "Visualiza notas, boletim, frequencia e tarefas do aluno vinculado.",
            "Envia justificativas de falta e acompanha o historico/status das justificativas.",
            "Agenda reunioes nos horarios disponibilizados por professores e cancela agendamentos.",
            "Solicita documentos em nome do aluno e acompanha documentos emitidos/assinados.",
            "Recebe comunicados, avisos e notificacoes relacionadas ao aluno ou segmento.",
            "Consulta biblioteca, emprestimos quando visiveis e cantina/cardapio/creditos conforme o fluxo do site.",
        ],
        "limits": [
            "Nao lanca notas, nao registra frequencia e nao corrige tarefas.",
            "So acessa dados do aluno vinculado ao seu cadastro.",
            "Nao cria horarios de reuniao; apenas agenda em slots livres.",
        ],
    },
    "Professor": {
        "summary": "Perfil operacional de sala de aula. Publica tarefas, registra frequencia, lanca notas, usa diario de classe, mural, comunicados, reunioes e reservas.",
        "menu": [
            "Avisos, Frequencia, Justificativas, Turmas, Reunioes, Laboratorios, Calendario e Comunicados.",
            "Em Turmas: Lancar Notas, Tarefas, Mural e Diario.",
        ],
        "features": [
            "Visualiza painel do professor com tarefas publicadas, entregas recebidas e indicadores de correcao.",
            "Lista turmas e disciplinas disponiveis para lancamento de notas e registros.",
            "Lanca e atualiza notas por aluno, disciplina, bimestre e ano letivo.",
            "Registra frequencia em lote para alunos da turma/disciplina.",
            "Cria justificativas quando necessario e visualiza principalmente as justificativas criadas por ele.",
            "Publica tarefas com prazo, pontuacao e arquivo; acompanha entregas, corrige, atribui nota e feedback.",
            "Cria, edita e consulta diario de classe; registra conteudo ministrado, observacoes e numero da aula.",
            "Publica posts no mural da turma, pode fixar e excluir posts.",
            "Cria comunicados e anexos, conforme permissao; recebe avisos e notificacoes.",
            "Cria horarios de reuniao se possuir cadastro de professor vinculado; consulta seus agendamentos.",
            "Reserva laboratorios/espacos, cancela reservas e consulta disponibilidade.",
            "Consulta analytics de risco e desempenho de turma quando acessa as rotas permitidas.",
        ],
        "limits": [
            "Nao gerencia escolas nem usuarios globais.",
            "Nao revisa/aprova justificativas, pois essa acao e restrita a coordenacao/direcao/admin.",
            "A listagem de tarefas do professor e filtrada pelas disciplinas vinculadas a ele.",
        ],
    },
    "Coordenador": {
        "summary": "Perfil de gestao pedagogica. Coordena turmas, alunos, professores, disciplinas, cronograma, justificativas, documentos, diario, comunicados, laboratorios e indicadores.",
        "menu": [
            "Avisos, Frequencia, Turmas, Administracao, Analytics, Comunicados, Calendario e Laboratorios.",
            "Em Turmas: Notas, Fazer justificativa, Prof. por Turma e Criar turma.",
            "Em Administracao: Log de Justificativas, Responsaveis vinculados, Designar aluno, Designar Professor, Cronograma de aula, Diario de Classe e Documentos.",
        ],
        "features": [
            "Visualiza painel da coordenacao com risco de reprovacao e indicadores pedagogicos.",
            "Cria turmas e lista turmas da escola.",
            "Lista alunos e designa aluno para uma turma.",
            "Lista professores, cria disciplinas e atribui professor a disciplina.",
            "Remove disciplinas quando necessario.",
            "Consulta responsaveis vinculados aos alunos e seus dados de vinculo.",
            "Visualiza, cria e revisa justificativas; aprova, rejeita ou retorna status pendente.",
            "Consulta e lanca notas; registra frequencia; acessa boletins e relatorios.",
            "Gerencia cronograma de aulas do ano letivo.",
            "Acessa diario de classe, pode registrar/editar entradas e gerar relatorio de cumprimento.",
            "Assina documentos solicitados por alunos/responsaveis e acompanha documentos emitidos.",
            "Cria comunicados e exclui comunicados quando permitido.",
            "Cria eventos no calendario e pode excluir eventos.",
            "Gerencia biblioteca em parte: cadastra/edita livros, registra emprestimos e devolucoes.",
            "Cria laboratorios/espacos reservaveis, reserva e cancela reservas.",
            "Consulta analytics de risco de reprovacao e desempenho por turma.",
        ],
        "limits": [
            "Nao acessa o painel DEV de escolas/usuarios globais, que e do admin.",
            "Nao deleta livros, pois a exclusao e restrita ao admin no backend.",
            "Criacao de slot de reuniao exige usuario com professor vinculado; coordenador pode visualizar/administrar conforme telas e rotas gerais, mas essa acao especifica depende desse vinculo.",
        ],
    },
}


PERMISSION_ROWS = [
    ("Notas", "Aluno/Responsavel ve dados proprios; Professor/Coordenador/Diretor/Admin lancam e editam", "Consulta notas, calcula media, gera boletim e PDF do boletim."),
    ("Frequencia", "Aluno/Responsavel ve dados proprios; Professor/Coordenador/Diretor/Admin registram", "Lista presencas/faltas, registra chamada em lote, calcula percentual e controla justificativas."),
    ("Tarefas", "Aluno entrega; Professor/Coordenador/Diretor/Admin publicam e corrigem", "Publicacao com arquivo, entrega por aluno, listagem de entregas, correcao, nota e feedback."),
    ("Comunicados", "Todos leem; Professor/Coordenador/Diretor/Admin criam; Coordenador/Diretor/Admin excluem", "Comunicados por segmento/turma, anexos e notificacoes."),
    ("Documentos", "Aluno/Responsavel solicitam; Coordenador/Diretor/Admin assinam", "Declaracao de matricula, historico parcial, atestado de frequencia e PDF assinado."),
    ("Reunioes", "Responsavel agenda; Professor cria slots; outros perfis consultam conforme tela", "Horarios disponiveis, agendamento, cancelamento e notificacao ao professor."),
    ("Biblioteca", "Todos consultam livros; Aluno/Admin/Coordenador emprestam; Admin/Coordenador devolvem", "Catalogo, filtros, emprestimos e devolucoes. Cadastro/edicao por Admin/Coordenador; exclusao por Admin."),
    ("Laboratorios", "Todos consultam; Professor/Coordenador/Diretor/Admin reservam", "Lista espacos, reservas por data/horario, criacao de laboratorio por Admin/Diretor/Coordenador."),
    ("Cronograma", "Todos autenticados consultam; Coordenador/Diretor/Admin salvam", "Grade semanal de aulas por ano letivo."),
    ("Diario de classe", "Perfis pedagogicos consultam; Professor/Coordenador/Diretor/Admin registram", "Conteudo ministrado, observacoes, edicao, exclusao e relatorio para gestao."),
    ("Mural", "Turma visualiza; Professor/Coordenador/Diretor/Admin publicam/fixam/excluem", "Posts da turma com texto/imagem/arquivo e fixacao."),
    ("Analytics", "Professor/Coordenador/Diretor/Admin", "Risco de reprovacao e desempenho por turma com base em notas e frequencia."),
    ("Administracao escolar", "Admin/Diretor/Coordenador em diferentes niveis", "Alunos, professores, turmas, disciplinas, responsaveis vinculados, auditoria e usuarios."),
]


def header_footer(canvas, doc):
    canvas.saveState()
    width, height = A4
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(CINZA)
    canvas.drawString(2 * cm, 1.2 * cm, "ATLAS - Funcionalidades por perfil")
    canvas.drawRightString(width - 2 * cm, 1.2 * cm, f"Pagina {doc.page}")
    canvas.setStrokeColor(BORDA)
    canvas.line(2 * cm, 1.55 * cm, width - 2 * cm, 1.55 * cm)
    canvas.restoreState()


def build():
    story = []
    story.append(p("ATLAS", "title"))
    story.append(p("Relatorio de funcionalidades por perfil de acesso", "subtitle"))
    story.append(HRFlowable(width="100%", thickness=2, color=AZUL))
    story.append(Spacer(1, 0.35 * cm))
    story.append(
        p(
            "Documento gerado a partir da estrutura atual do frontend e das rotas do backend do projeto. "
            "O objetivo e listar, de forma pratica, o que cada perfil consegue ver, acessar e executar dentro do site.",
            "body",
        )
    )
    story.append(Spacer(1, 0.2 * cm))
    meta = [
        [p("Projeto", "table_header"), p("ATLAS-master", "table_cell")],
        [p("Gerado em", "table_header"), p(datetime.now().strftime("%d/%m/%Y %H:%M"), "table_cell")],
        [p("Perfis cobertos", "table_header"), p("Admin, Aluno, Responsavel, Professor e Coordenador", "table_cell")],
    ]
    mt = Table(meta, colWidths=[3.4 * cm, 13.4 * cm])
    mt.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), AZUL),
                ("TEXTCOLOR", (0, 0), (0, -1), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.45, BORDA),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(mt)
    story.append(Spacer(1, 0.35 * cm))

    story.append(p("Resumo geral", "h1"))
    story.append(
        p(
            "O ATLAS combina acompanhamento escolar, comunicacao, gestao academica, documentos, biblioteca, "
            "calendario, tarefas, frequencia, notas, diario de classe, laboratorios e indicadores pedagogicos.",
            "body",
        )
    )
    story.append(access_table(COMMON_ROWS))
    story.append(Spacer(1, 0.2 * cm))

    story.append(p("Matriz rapida de permissoes", "h1"))
    story.append(access_table(PERMISSION_ROWS))

    for name, info in PROFILE_DATA.items():
        story.append(PageBreak())
        story.append(p(name, "h1"))
        story.append(p(info["summary"], "body"))
        story.append(p("Itens de menu e telas principais", "h2"))
        story.append(bullets(info["menu"]))
        story.append(p("O que este perfil faz", "h2"))
        story.append(bullets(info["features"]))
        story.append(p("Limites e observacoes", "h2"))
        story.append(bullets(info["limits"]))

    story.append(PageBreak())
    story.append(p("Observacoes finais", "h1"))
    story.append(
        bullets(
            [
                "Algumas permissoes aparecem no backend para mais perfis do que os itens exibidos no menu; o menu define a experiencia comum do usuario, enquanto a API define o controle real de acesso.",
                "O perfil diretor existe no projeto e compartilha varias permissoes de gestao com coordenador/admin, mas nao foi detalhado porque o pedido solicitou Admin, Aluno, Responsavel, Professor e Coordenador.",
                "As funcionalidades de documentos e boletim possuem geracao de PDF no backend.",
                "O fluxo de cantina no frontend atual descreve cardapio, historico e conta/tickets/creditos conforme o perfil.",
            ]
        )
    )

    doc = SimpleDocTemplate(
        str(OUT),
        pagesize=A4,
        leftMargin=2 * cm,
        rightMargin=2 * cm,
        topMargin=1.8 * cm,
        bottomMargin=2.1 * cm,
        title="ATLAS - Funcionalidades por perfil",
        author="Codex",
    )
    doc.build(story, onFirstPage=header_footer, onLaterPages=header_footer)
    return OUT


if __name__ == "__main__":
    path = build()
    print(path)
