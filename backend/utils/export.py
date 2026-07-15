"""Helpers para exportacao de relatorios em Excel (.xlsx).

Reaproveita o mesmo padrao usado pelos relatorios em PDF (reportlab): a rota
busca/autoriza os dados e delega a renderizacao para uma funcao utilitaria
generica, sem acoplamento ao schema de um relatorio especifico.
"""
from __future__ import annotations

import io
from typing import Sequence

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

_HEADER_FILL = PatternFill(start_color="1E40AF", end_color="1E40AF", fill_type="solid")
_HEADER_FONT = Font(color="FFFFFF", bold=True)


def build_xlsx(
    headers: Sequence[str],
    rows: Sequence[Sequence],
    sheet_name: str = "Relatorio",
) -> bytes:
    """Constroi um arquivo .xlsx a partir de cabecalhos e linhas tabulares.

    :param headers: lista de titulos de coluna.
    :param rows: lista de linhas, cada uma uma sequencia de valores na mesma
        ordem dos cabecalhos.
    :param sheet_name: nome da planilha (aba) gerada.
    :return: conteudo do arquivo .xlsx em bytes, pronto para ser enviado
        como resposta HTTP.
    """
    wb = Workbook()
    ws = wb.active
    ws.title = (sheet_name or "Relatorio")[:31]  # limite do Excel para nomes de aba

    for col_idx, header in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=col_idx, value=header)
        cell.fill = _HEADER_FILL
        cell.font = _HEADER_FONT
        cell.alignment = Alignment(vertical="center")

    for row_idx, row in enumerate(rows, start=2):
        for col_idx, value in enumerate(row, start=1):
            ws.cell(row=row_idx, column=col_idx, value=value)

    # Largura de coluna aproximada com base no maior conteudo.
    for col_idx, header in enumerate(headers, start=1):
        max_len = len(str(header))
        for row in rows:
            if col_idx - 1 < len(row) and row[col_idx - 1] is not None:
                max_len = max(max_len, len(str(row[col_idx - 1])))
        ws.column_dimensions[get_column_letter(col_idx)].width = min(max_len + 2, 60)

    ws.freeze_panes = "A2"

    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer.getvalue()


def build_xlsx_from_dicts(
    rows: Sequence[dict],
    headers: Sequence[str] | None = None,
    sheet_name: str = "Relatorio",
) -> bytes:
    """Variante de build_xlsx que aceita uma lista de dicts.

    Se `headers` nao for informado, usa as chaves do primeiro dict (ordem de
    insercao) como cabecalho.
    """
    if headers is None:
        headers = list(rows[0].keys()) if rows else []
    table_rows = [[row.get(h) for h in headers] for row in rows]
    return build_xlsx(headers, table_rows, sheet_name=sheet_name)
