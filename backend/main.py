import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import inspect, text
from config import settings
from database import engine, Base
from middleware.security import SecurityHeadersMiddleware, RateLimitMiddleware
from models.models import ContractLead, EmailVerificationToken
from routers import auth, notas, frequencia, comunicados, chat, biblioteca, ranking, calendario, cronograma, laboratorios, admin, atlas_ai, contracts
from routers import admin_global, coordenador
from routers import tarefas, conquistas, mural, reunioes, diario, documentos, risco, push_notifications, saude, suporte

os.makedirs("uploads/comunicados", exist_ok=True)
os.makedirs("uploads/justificativas", exist_ok=True)
os.makedirs("uploads/fotos", exist_ok=True)
os.makedirs("uploads/tarefas", exist_ok=True)
os.makedirs("uploads/mural", exist_ok=True)
os.makedirs("uploads/documentos", exist_ok=True)

Base.metadata.create_all(bind=engine)

# Migração segura: adiciona colunas ausentes sem destruir dados existentes
def _add_col_if_missing(conn, insp, table: str, col: str, definition: str):
    if table in insp.get_table_names():
        existing = [c["name"] for c in insp.get_columns(table)]
        if col not in existing:
            conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {col} {definition}"))


def _run_migrations():
    import random
    from routers.auth import gerar_codigo_responsavel
    from routers.admin_global import codigo_escolar_valido, gerar_codigo_escolar
    insp = inspect(engine)
    with engine.begin() as conn:
        first_email_verification_migration = "email_verification_tokens" not in insp.get_table_names()
        _add_col_if_missing(conn, insp, "usuarios", "escola_id", "INTEGER REFERENCES escolas(id)")
        _add_col_if_missing(conn, insp, "usuarios", "escola_vinculada_em", "TIMESTAMP NULL")
        _add_col_if_missing(conn, insp, "usuarios", "email_verificado", "BOOLEAN DEFAULT FALSE")
        if first_email_verification_migration and "usuarios" in insp.get_table_names():
            conn.execute(text("UPDATE usuarios SET email_verificado = TRUE"))

        _add_col_if_missing(conn, insp, "turmas",           "escola_id", "INTEGER REFERENCES escolas(id)")
        _add_col_if_missing(conn, insp, "comunicados",      "escola_id", "INTEGER REFERENCES escolas(id)")
        _add_col_if_missing(conn, insp, "eventos",          "escola_id", "INTEGER REFERENCES escolas(id)")
        _add_col_if_missing(conn, insp, "biblioteca_livros","escola_id", "INTEGER REFERENCES escolas(id)")
        _add_col_if_missing(conn, insp, "laboratorios",     "escola_id", "INTEGER REFERENCES escolas(id)")
        _add_col_if_missing(conn, insp, "cronograma_aulas", "escola_id", "INTEGER REFERENCES escolas(id)")
        _add_col_if_missing(conn, insp, "auditoria",        "escola_id", "INTEGER REFERENCES escolas(id)")
        _add_col_if_missing(conn, insp, "eventos",          "target_all", "BOOLEAN DEFAULT FALSE")
        _add_col_if_missing(conn, insp, "escolas",          "pacotes", "JSON")
        _add_col_if_missing(conn, insp, "escolas",          "pacote_redes_sociais_links", "JSON")
        _add_col_if_missing(conn, insp, "escolas",          "codigo", "VARCHAR(20)")
        _add_col_if_missing(conn, insp, "planos_sistema", "links_sociais", "JSON")
        _add_col_if_missing(conn, insp, "planos_sistema", "link_personalizado", "JSON")
        _add_col_if_missing(conn, insp, "planos_sistema", "posicoes_links", "JSON")

        if engine.dialect.name == "mysql":
            conn.execute(text(
                "ALTER TABLE usuarios MODIFY perfil "
                "ENUM('aluno','professor','coordenador','diretor','responsavel','admin') NOT NULL"
            ))

        for tbl in ["tarefas", "entregas_tarefa", "conquistas", "mural_posts",
                    "slots_reuniao", "agendamentos_reuniao", "diario_classe", "push_subscriptions",
                    "planos_sistema"]:
            if tbl not in insp.get_table_names():
                Base.metadata.tables[tbl].create(bind=engine)
        if "contract_leads" not in insp.get_table_names():
            ContractLead.__table__.create(bind=engine)
        if "email_verification_tokens" not in insp.get_table_names():
            EmailVerificationToken.__table__.create(bind=engine)

        if "alunos" in insp.get_table_names():
            _add_col_if_missing(conn, insp, "alunos", "codigo_responsavel", "VARCHAR(20)")
            alunos_sem_codigo = conn.execute(text(
                "SELECT id FROM alunos WHERE codigo_responsavel IS NULL OR codigo_responsavel = ''"
            )).fetchall()
            codigos = {
                row[0] for row in conn.execute(text(
                    "SELECT codigo_responsavel FROM alunos WHERE codigo_responsavel IS NOT NULL AND codigo_responsavel <> ''"
                )).fetchall()
            }
            for row in alunos_sem_codigo:
                codigo = gerar_codigo_responsavel()
                while codigo in codigos:
                    codigo = gerar_codigo_responsavel()
                codigos.add(codigo)
                conn.execute(
                    text("UPDATE alunos SET codigo_responsavel = :codigo WHERE id = :id"),
                    {"codigo": codigo, "id": row[0]},
                )
            index_names = {idx["name"] for idx in insp.get_indexes("alunos")}
            if "ix_alunos_codigo_responsavel" not in index_names:
                conn.execute(text(
                    "CREATE UNIQUE INDEX ix_alunos_codigo_responsavel ON alunos (codigo_responsavel)"
                ))
        if "turmas" in insp.get_table_names():
            cols_t = [c["name"] for c in insp.get_columns("turmas")]
            if "escola_id" not in cols_t:
                conn.execute(text("ALTER TABLE turmas ADD COLUMN escola_id INTEGER REFERENCES escolas(id)"))
        if "escolas" in insp.get_table_names():
            escolas = conn.execute(text("SELECT id, codigo FROM escolas")).fetchall()
            codigos_validos = {row[1] for row in escolas if codigo_escolar_valido(row[1])}
            for escola_id, codigo in escolas:
                if codigo_escolar_valido(codigo):
                    continue
                novo_codigo = gerar_codigo_escolar()
                while novo_codigo in codigos_validos:
                    novo_codigo = gerar_codigo_escolar()
                codigos_validos.add(novo_codigo)
                conn.execute(
                    text("UPDATE escolas SET codigo = :codigo WHERE id = :id"),
                    {"codigo": novo_codigo, "id": escola_id},
                )
        if "justificativas" in insp.get_table_names():
            cols_j = [c["name"] for c in insp.get_columns("justificativas")]
            if "criado_por" not in cols_j:
                conn.execute(text("ALTER TABLE justificativas ADD COLUMN criado_por INTEGER REFERENCES usuarios(id)"))

_run_migrations()

app = FastAPI(
    title="ATLAS API",
    description="Ambiente Tecnológico de Logística Acadêmica e Serviços",
    version="2.0.0",
    docs_url="/docs" if settings.DEV_MODE else None,
    redoc_url="/redoc" if settings.DEV_MODE else None,
)

app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(RateLimitMiddleware)

_origins = [settings.FRONTEND_URL]
_origins.extend(origin.strip() for origin in settings.ALLOWED_ORIGINS.split(",") if origin.strip())
if settings.DEV_MODE:
    _origins.extend([
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:8766",
        "http://127.0.0.1:8766",
        "http://localhost:5500",
        "http://127.0.0.1:5500",
    ])

_origins = settings.cors_origins()
app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")

app.include_router(auth.router,         prefix="/api/auth")
app.include_router(notas.router,        prefix="/api/notas")
app.include_router(frequencia.router,   prefix="/api/frequencia")
app.include_router(comunicados.router,  prefix="/api/comunicados")
app.include_router(chat.router,         prefix="/api/chat")
app.include_router(biblioteca.router,   prefix="/api/biblioteca")
app.include_router(ranking.router,      prefix="/api/ranking")
app.include_router(calendario.router,   prefix="/api/calendario")
app.include_router(cronograma.router,   prefix="/api/cronograma")

# Rota registrada separadamente para evitar conflito com /{evento_id:int}
from fastapi import Depends
from sqlalchemy.orm import Session
from database import get_db
from models.models import Evento, Usuario
from utils.security import require_perfil

@app.post("/api/calendario/sync-seed", tags=["Calendário"])
async def sync_seed_calendar(
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("admin", "diretor", "coordenador", "aluno", "responsavel")),
):
    from services.seed_calendar import get_seed_events
    _SEED_MARKER = "[SEED-PR]"
    escola_id = current_user.escola_id
    if not escola_id and current_user.aluno and current_user.aluno.usuario:
        escola_id = current_user.aluno.usuario.escola_id
    if not escola_id and current_user.responsavel and current_user.responsavel.aluno and current_user.responsavel.aluno.usuario:
        escola_id = current_user.responsavel.aluno.usuario.escola_id
    eventos, fonte = await get_seed_events()
    q_del = db.query(Evento).filter(Evento.descricao == _SEED_MARKER)
    if escola_id is not None:
        q_del = q_del.filter(Evento.escola_id == escola_id)
    else:
        q_del = q_del.filter(Evento.escola_id == None)
    q_del.delete(synchronize_session=False)
    for ev in eventos:
        db.add(Evento(
            titulo=ev["titulo"],
            descricao=_SEED_MARKER,
            tipo=ev["tipo"],
            cor=ev["cor"],
            data_inicio=ev["data_inicio"],
            data_fim=ev.get("data_fim"),
            criado_por=current_user.id,
            escola_id=escola_id,
        ))
    db.commit()
    return {"importados": len(eventos), "fonte": fonte}
app.include_router(laboratorios.router, prefix="/api/laboratorios")
app.include_router(admin.router,        prefix="/api/admin")
app.include_router(admin_global.router, prefix="/api/admin-global")
app.include_router(contracts.router,    prefix="/api/contracts")
app.include_router(coordenador.router,       prefix="/api/coordenador")
app.include_router(atlas_ai.router,          prefix="/api/atlas-ai")
app.include_router(tarefas.router,           prefix="/api/tarefas")
app.include_router(conquistas.router,        prefix="/api/conquistas")
app.include_router(mural.router,             prefix="/api/mural")
app.include_router(reunioes.router,          prefix="/api/reunioes")
app.include_router(diario.router,            prefix="/api/diario")
app.include_router(documentos.router,        prefix="/api/documentos")
app.include_router(risco.router,             prefix="/api/analytics")
app.include_router(push_notifications.router, prefix="/api/push")
app.include_router(saude.router,              prefix="/api/saude")
app.include_router(suporte.router,            prefix="/api/suporte")


@app.get("/")
def root():
    return {"sistema": "ATLAS", "versao": "2.0.0", "status": "online"}


@app.get("/health")
def health():
    return {"status": "ok"}
