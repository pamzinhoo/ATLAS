"""Audita vinculos duplicados responsavel/aluno sem alterar dados.

Uso:
  python tools/audit_responsavel_duplicates.py

O script usa a mesma DATABASE_URL do backend e retorna exit code 1 quando
encontra duplicados, para bloquear deploys/migracoes manuais com seguranca.
"""
from pathlib import Path
import sys

from sqlalchemy import text

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))

from database import engine  # noqa: E402


QUERY = text("""
SELECT
    r.aluno_id,
    r.id AS responsavel_id,
    u.email AS responsavel_email
FROM responsaveis r
LEFT JOIN usuarios u ON u.id = r.usuario_id
WHERE r.aluno_id IS NOT NULL
ORDER BY r.aluno_id ASC, r.id ASC
""")


def main() -> int:
    with engine.connect() as conn:
        rows = conn.execute(QUERY).mappings().all()

    grouped = {}
    for row in rows:
        grouped.setdefault(row["aluno_id"], []).append(row)
    duplicates = {aluno_id: items for aluno_id, items in grouped.items() if len(items) > 1}

    if not duplicates:
        print("OK: nenhum aluno com multiplos responsaveis encontrado.")
        return 0

    print("ATENCAO: foram encontrados vinculos duplicados responsavel/aluno.")
    print("Nao aplique uq_responsaveis_aluno_id antes de reconciliar manualmente:")
    for aluno_id, items in sorted(duplicates.items(), key=lambda item: (-len(item[1]), item[0])):
        ids = ",".join(str(item["responsavel_id"]) for item in items)
        emails = ",".join(str(item["responsavel_email"] or "-") for item in items)
        print(
            f"- aluno_id={aluno_id} total={len(items)} "
            f"responsavel_ids={ids} emails={emails}"
        )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
