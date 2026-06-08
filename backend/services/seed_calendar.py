import re
import httpx
from io import BytesIO
from pathlib import Path

SEED_PDF_URL = (
    "https://www.educacao.pr.gov.br/sites/default/arquivos_restritos/"
    "files/documento/2025-11/calendario_escolar2026.pdf"
)

# Cores do PDF SEED 2026 -> tipo e cor hex do site
_PDF_COLOR_MAP = {
    (0.99, 0.8,  0.6 ): ("ferias",       "#bfdbfe"),  # laranja claro = continuidade ferias
    (0.99, 0.75, 0.07): ("recesso",      "#f59e0b"),   # dourado = recesso escolar
    (0.71, 0.77, 0.9 ): ("ferias",       "#bfdbfe"),   # azul claro = continuidade ferias
    (0.93, 0.11, 0.14): ("feriado",      "#e74c3c"),   # vermelho = feriado
    (0.93, 0.12, 0.14): ("feriado",      "#e74c3c"),
    (0.88, 0.64, 0.79): ("ferias_2027",  "#f9a8d4"),   # rosa = ferias 2027
    (0.44, 0.68, 0.27): ("planejamento", "#bbf7d0"),   # verde = estudo/planejamento
    (0.96, 0.92, 0.01): ("encerramento", "#fde68a"),   # amarelo = inicio/termino aulas
    (0.28, 0.44, 0.71): ("trimestre",    "#3D5F97"),   # azul = inicio/termino trimestre
    (0.35, 0.35, 0.35): ("conselho",     "#94a3b8"),   # cinza = conselho de classe
}

# Regiões (x0,x1,y0,y1) de cada mês no PDF 595×842pt
_MES_REGIOES = {
    1:  (60,  200, 115, 210),
    2:  (210, 365, 115, 210),
    3:  (365, 540, 115, 210),
    4:  (60,  200, 215, 325),
    5:  (210, 365, 215, 325),
    6:  (365, 540, 215, 325),
    7:  (60,  200, 320, 425),
    8:  (210, 365, 320, 425),
    9:  (365, 540, 320, 425),
    10: (60,  200, 420, 535),
    11: (210, 365, 420, 535),
    12: (365, 540, 420, 535),
}

# Títulos humanizados por tipo para eventos que abrangem múltiplos dias
_TITULO_TIPO = {
    "ferias":       "Continuidade das Férias de Verão",
    "ferias_2027":  "Início das Férias de Verão 2027",
    "recesso":      "Recesso Escolar",
    "planejamento": "Estudo e Planejamento",
    "trimestre":    "Início/Término de Trimestre",
    "encerramento": "Início/Término das Aulas",
    "conselho":     "Conselho de Classe / Fechamento do Ano",
    "feriado":      "Feriado",
}

# Nomes dos feriados por data exata (sobrescreve título genérico)
_FERIADO_NOMES = {
    "2026-01-01": "Ano Novo",
    "2026-02-16": "Recesso – Carnaval",
    "2026-02-17": "Recesso – Carnaval",
    "2026-02-18": "Recesso – Carnaval (Quarta-feira de Cinzas)",
    "2026-04-03": "Paixão de Cristo",
    "2026-04-05": "Páscoa",
    "2026-04-21": "Tiradentes",
    "2026-05-01": "Dia do Trabalho",
    "2026-06-04": "Corpus Christi",
    "2026-09-07": "Independência do Brasil",
    "2026-10-12": "Nossa Senhora Aparecida",
    "2026-10-13": "Dia do Professor (antecipado)",
    "2026-11-02": "Finados",
    "2026-11-15": "Proclamação da República",
    "2026-11-20": "Zumbi e Consciência Negra",
    "2026-12-25": "Natal",
}

_ENCERRAMENTO_NOMES = {
    "2026-02-05": "Início das Aulas – 1º Trimestre",
    "2026-07-10": "Último dia antes do Recesso de Julho",
    "2026-07-27": "Retorno às Aulas após Recesso",
    "2026-12-18": "Encerramento do Ano Letivo – 3º Trimestre",
}

_TRIMESTRE_NOMES = {
    "2026-02-05": "Início do 1º Trimestre",
    "2026-05-14": "Término do 1º Trimestre",
    "2026-05-18": "Início do 2º Trimestre",
    "2026-09-04": "Término do 2º Trimestre",
    "2026-09-08": "Início do 3º Trimestre",
    "2026-12-18": "Término do 3º Trimestre",
}


def _titulo(tipo: str, data_iso: str) -> str:
    if tipo == "feriado":
        return _FERIADO_NOMES.get(data_iso, "Feriado")
    if tipo == "encerramento":
        return _ENCERRAMENTO_NOMES.get(data_iso, "Início/Término das Aulas")
    if tipo == "trimestre":
        return _TRIMESTRE_NOMES.get(data_iso, "Início/Término de Trimestre")
    return _TITULO_TIPO.get(tipo, tipo.capitalize())


def _parse_pdf_bytes(pdf_bytes: bytes) -> list[dict]:
    try:
        import pdfplumber
    except ImportError:
        return []

    with pdfplumber.open(BytesIO(pdf_bytes)) as pdf:
        page = pdf.pages[0]
        words = page.extract_words()

    # Coletar posições dos números de dias
    day_pos = []
    for w in words:
        try:
            d = int(w["text"].strip())
            if 1 <= d <= 31:
                day_pos.append({
                    "day": d,
                    "cx": (float(w["x0"]) + float(w["x1"])) / 2,
                    "cy": (float(w["top"]) + float(w["bottom"])) / 2,
                })
        except ValueError:
            pass

    def get_mes(x: float, y: float) -> int | None:
        for mes, (x0, x1, y0, y1) in _MES_REGIOES.items():
            if x0 <= x <= x1 and y0 <= y <= y1:
                return mes
        return None

    # Mapear retângulos coloridos → (mês, dia, tipo, cor)
    cell_map: dict[tuple, tuple] = {}
    with pdfplumber.open(BytesIO(pdf_bytes)) as pdf:
        page = pdf.pages[0]
        for r in page.rects:
            fill = r.get("non_stroking_color")
            if not fill or fill in [(1, 1, 1), 1, (0, 0, 0), 0]:
                continue
            k = tuple(round(c, 2) for c in (fill if isinstance(fill, tuple) else (fill, fill, fill)))
            if k not in _PDF_COLOR_MAP:
                continue

            cx = (r["x0"] + r["x1"]) / 2
            cy = (r["top"] + r["bottom"]) / 2
            mes = get_mes(cx, cy)
            if not mes:
                continue

            x0m, x1m, y0m, y1m = _MES_REGIOES[mes]
            best_day, best_dist = None, 1e9
            for dp in day_pos:
                if not (x0m <= dp["cx"] <= x1m and y0m <= dp["cy"] <= y1m):
                    continue
                dist = abs(dp["cx"] - cx) + abs(dp["cy"] - cy)
                if dist < best_dist:
                    best_dist = dist
                    best_day = dp["day"]

            if best_day and best_dist < 25:
                cell_map[(mes, best_day)] = _PDF_COLOR_MAP[k]

    if not cell_map:
        return []

    # Filtrar células "ferias" fora do período real de férias
    # (artefatos de grid do PDF: células de meses adjacentes que vazam)
    FERIAS_VALIDAS = {
        # Continuidade das férias de verão: jan e início de fev
        1: range(1, 32), 2: range(1, 5),
        # Férias 2027: fim de dezembro
        12: range(19, 32),
    }
    cleaned = {}
    for (mes, day), (tipo, cor) in cell_map.items():
        if tipo == "ferias":
            validos = FERIAS_VALIDAS.get(mes, range(0))
            if day not in validos:
                continue
        cleaned[(mes, day)] = (tipo, cor)
    cell_map = cleaned

    # Consolidar dias consecutivos do mesmo tipo em eventos únicos
    events: list[dict] = []
    by_mes: dict[int, list] = {}
    for (mes, day), (tipo, cor) in cell_map.items():
        by_mes.setdefault(mes, []).append((day, tipo, cor))

    for mes in sorted(by_mes):
        dias = sorted(by_mes[mes], key=lambda x: x[0])
        i = 0
        while i < len(dias):
            day, tipo, cor = dias[i]
            j = i + 1
            while j < len(dias) and dias[j][1] == tipo and dias[j][0] == dias[j - 1][0] + 1:
                j += 1
            d_inicio = f"2026-{mes:02d}-{day:02d}"
            d_fim = f"2026-{mes:02d}-{dias[j-1][0]:02d}"
            titulo = _titulo(tipo, d_inicio)
            events.append({
                "titulo": titulo,
                "data_inicio": d_inicio,
                "data_fim": d_fim,
                "tipo": tipo,
                "cor": cor,
            })
            i = j

    return events


async def _try_download(url: str) -> bytes | None:
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        ),
        "Accept": "application/pdf,*/*",
        "Referer": "https://www.educacao.pr.gov.br/",
    }
    async with httpx.AsyncClient(timeout=20, follow_redirects=True) as client:
        r = await client.get(url, headers=headers)
    if r.status_code == 200 and r.content[:4] == b"%PDF":
        return r.content
    return None


async def get_seed_events() -> tuple[list[dict], str]:
    """
    Retorna (eventos, fonte).
    Tenta: PDF local → PDF remoto SEED → dados estáticos.
    """
    # 1. PDF local (colocado pelo usuário em Desktop/fotos/)
    local_pdf = Path(r"C:\Users\Usuário\Desktop\fotos\calendario_escolar2026.pdf")
    if local_pdf.exists():
        try:
            parsed = _parse_pdf_bytes(local_pdf.read_bytes())
            if parsed:
                return parsed, "pdf_local"
        except Exception:
            pass

    # 2. PDF remoto da SEED
    try:
        pdf_bytes = await _try_download(SEED_PDF_URL)
        if pdf_bytes:
            parsed = _parse_pdf_bytes(pdf_bytes)
            if parsed:
                return parsed, "pdf_remoto"
    except Exception:
        pass

    # 3. Dados estáticos (extraídos e verificados do PDF SEED 2026)
    return _build_static(), "estatico"


def _build_static() -> list[dict]:
    return [
        # CONTINUIDADE DAS FÉRIAS (Jan 1 – Feb 2)
        {"titulo": "Continuidade das Férias de Verão", "data_inicio": "2026-01-01", "data_fim": "2026-02-02", "tipo": "ferias", "cor": "#bfdbfe"},
        # FERIADO: Ano Novo
        {"titulo": "Ano Novo", "data_inicio": "2026-01-01", "data_fim": "2026-01-01", "tipo": "feriado", "cor": "#e74c3c"},
        # SEMANA PEDAGÓGICA
        {"titulo": "Semana Pedagógica / Estudo e Planejamento", "data_inicio": "2026-02-03", "data_fim": "2026-02-04", "tipo": "planejamento", "cor": "#bbf7d0"},
        # INÍCIO DAS AULAS
        {"titulo": "Início das Aulas – 1º Trimestre", "data_inicio": "2026-02-05", "data_fim": "2026-02-05", "tipo": "encerramento", "cor": "#fde68a"},
        # RECESSO CARNAVAL
        {"titulo": "Recesso – Carnaval", "data_inicio": "2026-02-16", "data_fim": "2026-02-18", "tipo": "recesso", "cor": "#f59e0b"},
        # PONTO FACULTATIVO (ponte antes da Paixão)
        {"titulo": "Ponto Facultativo", "data_inicio": "2026-04-02", "data_fim": "2026-04-02", "tipo": "recesso", "cor": "#f59e0b"},
        # FERIADO: Paixão de Cristo
        {"titulo": "Paixão de Cristo", "data_inicio": "2026-04-03", "data_fim": "2026-04-03", "tipo": "feriado", "cor": "#e74c3c"},
        # FERIADO: Páscoa
        {"titulo": "Páscoa", "data_inicio": "2026-04-05", "data_fim": "2026-04-05", "tipo": "feriado", "cor": "#e74c3c"},
        # PONTO FACULTATIVO (ponte antes de Tiradentes)
        {"titulo": "Ponto Facultativo", "data_inicio": "2026-04-20", "data_fim": "2026-04-20", "tipo": "recesso", "cor": "#f59e0b"},
        # FERIADO: Tiradentes
        {"titulo": "Tiradentes", "data_inicio": "2026-04-21", "data_fim": "2026-04-21", "tipo": "feriado", "cor": "#e74c3c"},
        # FERIADO: Dia do Trabalho
        {"titulo": "Dia do Trabalho", "data_inicio": "2026-05-01", "data_fim": "2026-05-01", "tipo": "feriado", "cor": "#e74c3c"},
        # TÉRMINO 1º TRIMESTRE
        {"titulo": "Término do 1º Trimestre", "data_inicio": "2026-05-14", "data_fim": "2026-05-14", "tipo": "trimestre", "cor": "#3D5F97"},
        # ESTUDO E PLANEJAMENTO (entre trimestres)
        {"titulo": "Estudo e Planejamento", "data_inicio": "2026-05-15", "data_fim": "2026-05-15", "tipo": "planejamento", "cor": "#bbf7d0"},
        # INÍCIO 2º TRIMESTRE
        {"titulo": "Início do 2º Trimestre", "data_inicio": "2026-05-18", "data_fim": "2026-05-18", "tipo": "trimestre", "cor": "#3D5F97"},
        # FERIADO: Corpus Christi
        {"titulo": "Corpus Christi", "data_inicio": "2026-06-04", "data_fim": "2026-06-04", "tipo": "feriado", "cor": "#e74c3c"},
        # PONTO FACULTATIVO (ponte após Corpus Christi)
        {"titulo": "Ponto Facultativo", "data_inicio": "2026-06-05", "data_fim": "2026-06-05", "tipo": "recesso", "cor": "#f59e0b"},
        # ÚLTIMO DIA ANTES DO RECESSO
        {"titulo": "Último dia antes do Recesso de Julho", "data_inicio": "2026-07-10", "data_fim": "2026-07-10", "tipo": "encerramento", "cor": "#fde68a"},
        # RECESSO ESCOLAR DE JULHO
        {"titulo": "Recesso Escolar de Julho", "data_inicio": "2026-07-13", "data_fim": "2026-07-22", "tipo": "recesso", "cor": "#f59e0b"},
        # ESTUDO E PLANEJAMENTO (após recesso)
        {"titulo": "Estudo e Planejamento", "data_inicio": "2026-07-23", "data_fim": "2026-07-24", "tipo": "planejamento", "cor": "#bbf7d0"},
        # RETORNO ÀS AULAS
        {"titulo": "Retorno às Aulas após Recesso", "data_inicio": "2026-07-27", "data_fim": "2026-07-27", "tipo": "encerramento", "cor": "#fde68a"},
        # TÉRMINO 2º TRIMESTRE
        {"titulo": "Término do 2º Trimestre", "data_inicio": "2026-09-04", "data_fim": "2026-09-04", "tipo": "trimestre", "cor": "#3D5F97"},
        # FERIADO: Independência
        {"titulo": "Independência do Brasil", "data_inicio": "2026-09-07", "data_fim": "2026-09-07", "tipo": "feriado", "cor": "#e74c3c"},
        # INÍCIO 3º TRIMESTRE
        {"titulo": "Início do 3º Trimestre", "data_inicio": "2026-09-08", "data_fim": "2026-09-08", "tipo": "trimestre", "cor": "#3D5F97"},
        # FERIADO: N. Sra Aparecida
        {"titulo": "Nossa Senhora Aparecida", "data_inicio": "2026-10-12", "data_fim": "2026-10-12", "tipo": "feriado", "cor": "#e74c3c"},
        # DIA DO PROFESSOR (antecipado)
        {"titulo": "Dia do Professor (antecipado)", "data_inicio": "2026-10-13", "data_fim": "2026-10-13", "tipo": "recesso", "cor": "#f59e0b"},
        # FERIADO: Finados
        {"titulo": "Finados", "data_inicio": "2026-11-02", "data_fim": "2026-11-02", "tipo": "feriado", "cor": "#e74c3c"},
        # FERIADO: Proclamação da República
        {"titulo": "Proclamação da República", "data_inicio": "2026-11-15", "data_fim": "2026-11-15", "tipo": "feriado", "cor": "#e74c3c"},
        # FERIADO: Consciência Negra
        {"titulo": "Zumbi e Consciência Negra", "data_inicio": "2026-11-20", "data_fim": "2026-11-20", "tipo": "feriado", "cor": "#e74c3c"},
        # ENCERRAMENTO DO ANO LETIVO
        {"titulo": "Encerramento do Ano Letivo – 3º Trimestre", "data_inicio": "2026-12-18", "data_fim": "2026-12-18", "tipo": "encerramento", "cor": "#fde68a"},
        # FECHAMENTO / CONSELHO FINAL
        {"titulo": "Conselho de Classe / Fechamento do Ano", "data_inicio": "2026-12-19", "data_fim": "2026-12-19", "tipo": "conselho", "cor": "#94a3b8"},
        # INÍCIO DAS FÉRIAS 2027
        {"titulo": "Início das Férias de Verão 2027", "data_inicio": "2026-12-23", "data_fim": "2026-12-31", "tipo": "ferias_2027", "cor": "#f9a8d4"},
        # FERIADO: Natal
        {"titulo": "Natal", "data_inicio": "2026-12-25", "data_fim": "2026-12-25", "tipo": "feriado", "cor": "#e74c3c"},
    ]
