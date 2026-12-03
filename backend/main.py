import io
import logging
import mimetypes
import os
from pathlib import Path
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session
from config import settings
from database import engine, Base, get_db
from middleware.security import CsrfProtectionMiddleware, SecurityHeadersMiddleware, RateLimitMiddleware
from models.models import ContractLead, EmailVerificationToken, MFABackupCode, PasswordResetToken, MagicLinkToken, RefreshToken, TransferenciaAluno, Usuario
from routers import auth, notas, frequencia, comunicados, chat, realtime, biblioteca, ranking, calendario, cronograma, laboratorios, admin, contracts
from routers import admin_global, coordenador
from routers import tarefas, conquistas, mural, reunioes, diario, documentos, risco, push_notifications, saude, suporte, transferencias, atividades, cantina
from routers import alertas as alertas_router
from services import storage
from services import realtime as realtime_service
from utils.security import get_current_user

os.makedirs("uploads/comunicados", exist_ok=True)
os.makedirs("uploads/justificativas", exist_ok=True)
os.makedirs("uploads/fotos", exist_ok=True)
os.makedirs("uploads/tarefas", exist_ok=True)
os.makedirs("uploads/mural", exist_ok=True)
os.makedirs("uploads/documentos", exist_ok=True)
os.makedirs("uploads/atividades", exist_ok=True)
os.makedirs("uploads/biblioteca", exist_ok=True)

Base.metadata.create_all(bind=engine)

# Migração segura: adiciona colunas ausentes sem destruir dados existentes
def _add_col_if_missing(conn, insp, table: str, col: str, definition: str):
    # Use um inspector novo dentro da transacao. O inspector antigo pode ficar
    # com cache de colunas/tabelas e causar ALTER duplicado em deploy.
    current_insp = inspect(conn)
    if table in current_insp.get_table_names():
        existing = {c["name"] for c in current_insp.get_columns(table)}
        if col not in existing:
            conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {col} {definition}"))


def _create_index_if_missing(conn, insp, table: str, index_name: str, columns: str):
    # Nunca deixe indice opcional derrubar o deploy. Bancos antigos podem nao ter
    # todas as colunas esperadas pelos modelos atuais.
    current_insp = inspect(conn)
    if table not in current_insp.get_table_names():
        return

    existing = {idx["name"] for idx in current_insp.get_indexes(table)}
    if index_name in existing:
        return

    table_cols = {c["name"] for c in current_insp.get_columns(table)}
    requested_cols = [
        col.strip().split()[0].strip('`"')
        for col in columns.split(",")
        if col.strip()
    ]
    missing_cols = [col for col in requested_cols if col not in table_cols]
    if missing_cols:
        print(
            f"[migrations] Pulando indice {index_name}: "
            f"coluna(s) ausente(s) em {table}: {', '.join(missing_cols)}"
        )
        return

    conn.execute(text(f"CREATE INDEX {index_name} ON {table} ({columns})"))


def _create_unique_index_if_missing(conn, insp, table: str, index_name: str, columns: str):
    current_insp = inspect(conn)
    if table not in current_insp.get_table_names():
        return

    existing = {idx["name"] for idx in current_insp.get_indexes(table)}
    if index_name in existing:
        return

    table_cols = {c["name"] for c in current_insp.get_columns(table)}
    requested_cols = [
        col.strip().split()[0].strip('`"')
        for col in columns.split(",")
        if col.strip()
    ]
    missing_cols = [col for col in requested_cols if col not in table_cols]
    if missing_cols:
        print(
            f"[migrations] Pulando indice unico {index_name}: "
            f"coluna(s) ausente(s) em {table}: {', '.join(missing_cols)}"
        )
        return

    conn.execute(text(f"CREATE UNIQUE INDEX {index_name} ON {table} ({columns})"))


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
        _add_col_if_missing(conn, insp, "usuarios", "session_version", "INTEGER DEFAULT 0")
        if first_email_verification_migration and "usuarios" in insp.get_table_names():
            conn.execute(text("UPDATE usuarios SET email_verificado = TRUE"))

        _add_col_if_missing(conn, insp, "turmas",           "escola_id", "INTEGER REFERENCES escolas(id)")
        _add_col_if_missing(conn, insp, "comunicados",      "escola_id", "INTEGER REFERENCES escolas(id)")
        _add_col_if_missing(conn, insp, "notificacoes",     "comunicado_id", "INTEGER REFERENCES comunicados(id)")
        _add_col_if_missing(conn, insp, "notificacoes",     "oculta", "BOOLEAN DEFAULT FALSE")
        _add_col_if_missing(conn, insp, "eventos",          "escola_id", "INTEGER REFERENCES escolas(id)")
        _add_col_if_missing(conn, insp, "biblioteca_livros","escola_id", "INTEGER REFERENCES escolas(id)")
        _add_col_if_missing(conn, insp, "laboratorios",     "escola_id", "INTEGER REFERENCES escolas(id)")
        _add_col_if_missing(conn, insp, "cronograma_aulas", "escola_id", "INTEGER REFERENCES escolas(id)")
        _add_col_if_missing(conn, insp, "documentos",       "escola_id", "INTEGER REFERENCES escolas(id)")
        _add_col_if_missing(conn, insp, "auditoria",        "escola_id", "INTEGER REFERENCES escolas(id)")
        _add_col_if_missing(conn, insp, "eventos",          "target_all", "BOOLEAN DEFAULT FALSE")
        _add_col_if_missing(conn, insp, "escolas",          "pacotes", "JSON")
        _add_col_if_missing(conn, insp, "escolas",          "pacote_redes_sociais_links", "JSON")
        _add_col_if_missing(conn, insp, "escolas",          "codigo", "VARCHAR(20)")
        _add_col_if_missing(conn, insp, "planos_sistema", "links_sociais", "JSON")
        _add_col_if_missing(conn, insp, "tarefas",    "slot_nota", "VARCHAR(30)")
        _add_col_if_missing(conn, insp, "atividades", "slot_nota", "VARCHAR(30)")
        _add_col_if_missing(conn, insp, "planos_sistema", "link_personalizado", "JSON")
        _add_col_if_missing(conn, insp, "planos_sistema", "posicoes_links", "JSON")
        _add_col_if_missing(conn, insp, "tarefas",   "bimestre", "INTEGER")
        _add_col_if_missing(conn, insp, "tarefas",   "ano_letivo", "INTEGER")
        _add_col_if_missing(conn, insp, "notas",     "nota_recuperacao_2", "FLOAT")
        _add_col_if_missing(conn, insp, "atividades", "disciplina_id", "INTEGER REFERENCES disciplinas(id)")
        _add_col_if_missing(conn, insp, "atividades", "bimestre", "INTEGER")
        _add_col_if_missing(conn, insp, "atividades", "ano_letivo", "INTEGER")
        _add_col_if_missing(conn, insp, "tickets_suporte", "pessoal", "BOOLEAN DEFAULT FALSE")
        _add_col_if_missing(conn, insp, "biblioteca_livros", "descricao", "TEXT")
        _add_col_if_missing(conn, insp, "biblioteca_livros", "turma_id", "INTEGER REFERENCES turmas(id)")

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
        if "refresh_tokens" not in insp.get_table_names():
            RefreshToken.__table__.create(bind=engine)
        _add_col_if_missing(conn, insp, "usuarios", "mfa_enabled", "BOOLEAN DEFAULT FALSE")
        _add_col_if_missing(conn, insp, "usuarios", "mfa_secret_enc", "VARCHAR(500) NULL")
        _add_col_if_missing(conn, insp, "usuarios", "mfa_pending_secret_enc", "VARCHAR(500) NULL")
        _add_col_if_missing(conn, insp, "usuarios", "mfa_pending_created_at", "TIMESTAMP NULL")
        _add_col_if_missing(conn, insp, "usuarios", "provider", "VARCHAR(50) NULL")
        _add_col_if_missing(conn, insp, "usuarios", "provider_sub", "VARCHAR(500) NULL")
        _add_col_if_missing(conn, insp, "responsaveis", "alertas_desligados", "JSON NULL")
        if "mfa_backup_codes" not in insp.get_table_names():
            MFABackupCode.__table__.create(bind=engine)
        if "password_reset_tokens" not in insp.get_table_names():
            PasswordResetToken.__table__.create(bind=engine)
        if "magic_link_tokens" not in insp.get_table_names():
            MagicLinkToken.__table__.create(bind=engine)
        if "transferencias_aluno" not in insp.get_table_names():
            TransferenciaAluno.__table__.create(bind=engine)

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

        # Índices importantes para produção/multi-escola. Sem isso, listas grandes começam a travar.
        if "documentos" in insp.get_table_names():
            cols_d = {c["name"] for c in inspect(conn).get_columns("documentos")}
            if "escola_id" in cols_d:
                conn.execute(text(
                    "UPDATE documentos "
                    "SET escola_id = ("
                    "SELECT usuarios.escola_id FROM alunos "
                    "JOIN usuarios ON usuarios.id = alunos.usuario_id "
                    "WHERE alunos.id = documentos.aluno_id"
                    ") "
                    "WHERE escola_id IS NULL AND aluno_id IS NOT NULL"
                ))

        _create_index_if_missing(conn, insp, "usuarios", "ix_usuarios_email_lookup", "email")
        _create_index_if_missing(conn, insp, "usuarios", "ix_usuarios_escola_perfil", "escola_id, perfil")
        _create_index_if_missing(conn, insp, "alunos", "ix_alunos_usuario_lookup", "usuario_id")
        _create_index_if_missing(conn, insp, "alunos", "ix_alunos_turma_lookup", "turma_id")
        _create_index_if_missing(conn, insp, "professores", "ix_professores_usuario_lookup", "usuario_id")
        _create_index_if_missing(conn, insp, "documentos", "ix_documentos_escola_created", "escola_id, created_at")
        _create_index_if_missing(conn, insp, "comunicados", "ix_comunicados_escola_created", "escola_id, created_at")
        _create_index_if_missing(conn, insp, "notificacoes", "ix_notificacoes_usuario_created", "usuario_id, created_at")
        _create_index_if_missing(conn, insp, "contract_leads", "ix_contract_leads_status_created", "status, created_at")
        _create_index_if_missing(conn, insp, "auditoria", "ix_auditoria_usuario_created", "usuario_id, created_at")
        _create_index_if_missing(conn, insp, "auditoria", "ix_auditoria_escola_created", "escola_id, created_at")
        # Usado pelo dashboard admin (ultimo login/logout por diretor). Sem isso o
        # filtro por acao ainda varre todas as linhas do usuario antes de agrupar.
        _create_index_if_missing(conn, insp, "auditoria", "ix_auditoria_usuario_acao_created", "usuario_id, acao, created_at")
        if "responsaveis" in inspect(conn).get_table_names():
            duplicate_links = conn.execute(text(
                "SELECT aluno_id FROM responsaveis "
                "WHERE aluno_id IS NOT NULL "
                "GROUP BY aluno_id HAVING COUNT(*) > 1 LIMIT 1"
            )).fetchone()
            if duplicate_links:
                print("[migrations] Pulando uq_responsaveis_aluno_id: existem alunos com mais de um responsavel.")
            else:
                _create_unique_index_if_missing(
                    conn, insp, "responsaveis", "uq_responsaveis_aluno_id", "aluno_id"
                )

_run_migrations()

_debug_docs_enabled = settings.debug_endpoints_enabled()

app = FastAPI(
    title="ATLAS API",
    description="Ambiente Tecnológico de Logística Acadêmica e Serviços",
    version="2.0.0",
    docs_url="/docs" if _debug_docs_enabled else None,
    redoc_url="/redoc" if _debug_docs_enabled else None,
    openapi_url="/openapi.json" if _debug_docs_enabled else None,
)

app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(RateLimitMiddleware)
app.add_middleware(CsrfProtectionMiddleware)

_origins = settings.cors_origins()

app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_logger = logging.getLogger("atlas.unhandled")


@app.on_event("startup")
async def _bind_realtime_loop():
    import asyncio
    realtime_service.bind_loop(asyncio.get_running_loop())


@app.on_event("startup")
async def _agendar_alertas_diarios():
    """Roda os alertas de tarefa uma vez por dia, depois das 7h (Brasilia).
    A rotina e idempotente (nao repete aviso), entao rodar em mais de uma
    instancia ou reiniciar o servidor nao duplica nada."""
    import asyncio
    from database import SessionLocal
    from services import alertas as alertas_service

    async def _loop():
        ultimo_dia = None
        await asyncio.sleep(10 * 60)
        while True:
            agora = alertas_service.agora_brasilia()
            if agora.hour >= 7 and ultimo_dia != agora.date():
                def _rodar():
                    db = SessionLocal()
                    try:
                        alertas_service.rodar_alertas_diarios(db)
                    finally:
                        db.close()
                try:
                    await asyncio.to_thread(_rodar)
                    ultimo_dia = agora.date()
                except Exception:
                    _logger.warning("alertas.falha_rotina_diaria", exc_info=True)
            await asyncio.sleep(30 * 60)

    asyncio.get_running_loop().create_task(_loop())


@app.exception_handler(Exception)
async def _unhandled_exception_handler(request: Request, exc: Exception):
    # Sem este handler, uma excecao nao tratada (ex: violacao de FK) escapa da
    # pilha de middlewares antes do CORSMiddleware conseguir adicionar os
    # headers de CORS na resposta de erro. O navegador entao bloqueia a
    # resposta e o fetch() do frontend estoura como falha de rede generica
    # ("Sem conexao com o servidor"), escondendo o erro real. Retornar aqui um
    # JSONResponse comum mantém a resposta dentro do fluxo normal de
    # middlewares, preservando os headers de CORS e dando um erro legivel.
    _logger.exception("Erro nao tratado em %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={"detail": "Erro interno no servidor. Tente novamente em instantes."},
    )

UPLOADS_ROOT = Path("uploads").resolve()
PUBLIC_UPLOAD_DIRS = {"fotos"}
PRIVATE_UPLOAD_DIRS = {"comunicados", "documentos", "tarefas", "justificativas", "mural", "atividades", "biblioteca"}


def _upload_file_path(file_path: str) -> Path:
    clean = file_path.replace("\\", "/").lstrip("/")
    if not clean or ".." in clean.split("/"):
        raise HTTPException(404, "Arquivo nao encontrado")
    path = (UPLOADS_ROOT / clean).resolve()
    if UPLOADS_ROOT not in path.parents or not path.is_file():
        raise HTTPException(404, "Arquivo nao encontrado")
    return path


def _upload_url(file_path: str) -> str:
    return "/uploads/" + file_path.replace("\\", "/").lstrip("/")


def _serve_upload(file_path: str):
    """Serve um upload (subdir/filename) tanto do disco local quanto de um
    bucket S3-compativel, dependendo de storage.using_s3()."""
    clean = file_path.replace("\\", "/").lstrip("/")
    if not clean or ".." in clean.split("/"):
        raise HTTPException(404, "Arquivo nao encontrado")
    if not storage.using_s3():
        return FileResponse(_upload_file_path(clean))
    subdir, _, filename = clean.partition("/")
    content = storage.read_bytes(subdir, filename) if filename else None
    if content is None:
        raise HTTPException(404, "Arquivo nao encontrado")
    media_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
    return StreamingResponse(io.BytesIO(content), media_type=media_type)


def _same_school(user: Usuario, escola_id: int | None) -> bool:
    return user.perfil.value == "admin" or (user.escola_id is not None and user.escola_id == escola_id)


def _ensure_tarefa_upload_access(db: Session, url: str, current_user: Usuario):
    from models.models import Disciplina, EntregaTarefa, Tarefa

    tarefa = db.query(Tarefa).filter(Tarefa.arquivo_url == url, Tarefa.ativo == True).first()
    entrega = None
    if not tarefa:
        entrega = db.query(EntregaTarefa).filter(EntregaTarefa.arquivo_url == url).first()
        tarefa = entrega.tarefa if entrega else None
    if not tarefa:
        raise HTTPException(404, "Arquivo nao encontrado")

    perfil = current_user.perfil.value
    if perfil == "admin":
        return
    if perfil in ("coordenador", "diretor"):
        if not _same_school(current_user, tarefa.escola_id):
            raise HTTPException(403, "Acesso negado")
        return
    if perfil == "professor":
        if not current_user.professor:
            raise HTTPException(403, "Acesso negado")
        vinculo = db.query(Disciplina).filter(
            Disciplina.id == tarefa.disciplina_id,
            Disciplina.professor_id == current_user.professor.id,
        ).first()
        if not vinculo:
            raise HTTPException(403, "Acesso negado")
        return
    aluno = current_user.aluno
    if perfil == "responsavel" and current_user.responsavel:
        aluno = current_user.responsavel.aluno
    if perfil in ("aluno", "responsavel") and aluno:
        if entrega and entrega.aluno_id != aluno.id:
            raise HTTPException(403, "Acesso negado")
        if tarefa.turma_id and tarefa.turma_id != aluno.turma_id:
            raise HTTPException(403, "Acesso negado")
        return
    raise HTTPException(403, "Acesso negado")


def _ensure_comunicado_upload_access(db: Session, url: str, current_user: Usuario):
    from models.models import Comunicado

    com = db.query(Comunicado).filter(Comunicado.arquivo_url == url).first()
    if not com:
        raise HTTPException(404, "Arquivo nao encontrado")
    if current_user.perfil.value == "admin":
        return
    if current_user.escola_id != com.escola_id:
        raise HTTPException(403, "Acesso negado")
    if current_user.perfil.value == "aluno":
        turma_id = current_user.aluno.turma_id if current_user.aluno else None
        if com.segmento not in ("geral", "aluno") and not (com.segmento == "turma" and com.turma_id == turma_id):
            raise HTTPException(403, "Acesso negado")
    if current_user.perfil.value == "responsavel":
        aluno = current_user.responsavel.aluno if current_user.responsavel else None
        turma_id = aluno.turma_id if aluno else None
        if com.segmento not in ("geral", "responsavel") and not (com.segmento == "turma" and com.turma_id == turma_id):
            raise HTTPException(403, "Acesso negado")


def _ensure_documento_upload_access(db: Session, url: str, current_user: Usuario):
    from models.models import Documento
    from routers.documentos import _ensure_documento_access

    doc = db.query(Documento).filter(Documento.arquivo_url == url).first()
    if not doc:
        raise HTTPException(404, "Arquivo nao encontrado")
    _ensure_documento_access(db, doc, current_user)


def _ensure_justificativa_upload_access(db: Session, url: str, current_user: Usuario):
    from models.models import Disciplina, Justificativa

    just = db.query(Justificativa).filter(Justificativa.arquivo_url == url).first()
    if not just:
        raise HTTPException(404, "Arquivo nao encontrado")
    perfil = current_user.perfil.value
    if perfil == "admin":
        return
    aluno = just.aluno
    escola_id = aluno.usuario.escola_id if aluno and aluno.usuario else None
    if perfil in ("coordenador", "diretor"):
        if not _same_school(current_user, escola_id):
            raise HTTPException(403, "Acesso negado")
        return
    if perfil == "professor":
        if not current_user.professor or not aluno or not aluno.turma_id:
            raise HTTPException(403, "Acesso negado")
        vinculo = db.query(Disciplina).filter(
            Disciplina.turma_id == aluno.turma_id,
            Disciplina.professor_id == current_user.professor.id,
        ).first()
        if not vinculo:
            raise HTTPException(403, "Acesso negado")
        return
    if perfil == "aluno" and current_user.aluno and current_user.aluno.id == just.aluno_id:
        return
    if perfil == "responsavel" and current_user.responsavel and current_user.responsavel.aluno_id == just.aluno_id:
        return
    raise HTTPException(403, "Acesso negado")



def _ensure_mural_upload_access(db: Session, url: str, current_user: Usuario):
    from models.models import MuralPost

    post = db.query(MuralPost).filter(MuralPost.arquivo_url == url).first()
    if not post:
        raise HTTPException(404, "Arquivo nao encontrado")
    perfil = current_user.perfil.value
    if perfil == "admin":
        return
    if not current_user.escola_id or post.escola_id != current_user.escola_id:
        raise HTTPException(403, "Acesso negado")
    if perfil == "aluno":
        turma_id = current_user.aluno.turma_id if current_user.aluno else None
        if post.turma_id and post.turma_id != turma_id:
            raise HTTPException(403, "Acesso negado")
    if perfil == "responsavel":
        aluno = current_user.responsavel.aluno if current_user.responsavel else None
        turma_id = aluno.turma_id if aluno else None
        if post.turma_id and post.turma_id != turma_id:
            raise HTTPException(403, "Acesso negado")


def _ensure_biblioteca_upload_access(db: Session, url: str, current_user: Usuario):
    from models.models import Livro

    livro = db.query(Livro).filter(Livro.capa_url == url).first()
    if not livro:
        raise HTTPException(404, "Arquivo nao encontrado")
    perfil = current_user.perfil.value
    if perfil == "admin":
        return
    if not current_user.escola_id or livro.escola_id != current_user.escola_id:
        raise HTTPException(403, "Acesso negado")
    if perfil == "aluno":
        turma_id = current_user.aluno.turma_id if current_user.aluno else None
        if livro.turma_id and livro.turma_id != turma_id:
            raise HTTPException(403, "Acesso negado")
    if perfil == "responsavel":
        aluno = current_user.responsavel.aluno if current_user.responsavel else None
        turma_id = aluno.turma_id if aluno else None
        if livro.turma_id and livro.turma_id != turma_id:
            raise HTTPException(403, "Acesso negado")


def _ensure_atividade_upload_access(db: Session, file_path: str, current_user: Usuario):
    from models.models import Atividade, AtividadeEntrega, AtividadeEntregaArquivo, AtividadeTurma, Disciplina

    caminho = f"uploads/atividades/{file_path}"
    arquivo = db.query(AtividadeEntregaArquivo).filter(
        AtividadeEntregaArquivo.caminho_armazenado == caminho
    ).first()
    if not arquivo:
        raise HTTPException(404, "Arquivo nao encontrado")
    entrega = db.query(AtividadeEntrega).filter(AtividadeEntrega.id == arquivo.entrega_id).first()
    atividade = db.query(Atividade).filter(Atividade.id == entrega.atividade_id).first() if entrega else None
    if not entrega or not atividade:
        raise HTTPException(404, "Arquivo nao encontrado")

    perfil = current_user.perfil.value
    if perfil == "admin":
        return
    if current_user.aluno and current_user.aluno.id == entrega.aluno_id:
        return
    if atividade.autor_id == current_user.id:
        return
    if perfil == "professor" and current_user.professor:
        turma_ids = [t.turma_id for t in db.query(AtividadeTurma).filter(AtividadeTurma.atividade_id == atividade.id).all()]
        if turma_ids and db.query(Disciplina).filter(
            Disciplina.turma_id.in_(turma_ids),
            Disciplina.professor_id == current_user.professor.id,
            Disciplina.ativo == True,
        ).first():
            return
    if perfil in ("coordenador", "diretor") and _same_school(current_user, atividade.escola_id):
        return
    raise HTTPException(403, "Acesso negado")


@app.get("/uploads/atividades/{file_path:path}", include_in_schema=False)
def private_atividade_upload(
    file_path: str,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    _ensure_atividade_upload_access(db, file_path, current_user)
    return _serve_upload(f"atividades/{file_path}")


@app.get("/uploads/mural/{file_path:path}", include_in_schema=False)
def private_mural_upload(
    file_path: str,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    url = _upload_url(f"mural/{file_path}")
    _ensure_mural_upload_access(db, url, current_user)
    return _serve_upload(f"mural/{file_path}")


@app.get("/uploads/fotos/{file_path:path}", include_in_schema=False)
def public_foto_upload(file_path: str):
    return _serve_upload(f"fotos/{file_path}")


@app.get("/uploads/{file_path:path}", include_in_schema=False)
def private_upload(
    file_path: str,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    prefix = file_path.replace("\\", "/").lstrip("/").split("/", 1)[0]
    if prefix in PUBLIC_UPLOAD_DIRS:
        return _serve_upload(file_path)
    if prefix not in PRIVATE_UPLOAD_DIRS:
        raise HTTPException(404, "Arquivo nao encontrado")

    url = _upload_url(file_path)
    if prefix == "documentos":
        _ensure_documento_upload_access(db, url, current_user)
    elif prefix == "comunicados":
        _ensure_comunicado_upload_access(db, url, current_user)
    elif prefix == "tarefas":
        _ensure_tarefa_upload_access(db, url, current_user)
    elif prefix == "justificativas":
        _ensure_justificativa_upload_access(db, url, current_user)
    elif prefix == "mural":
        _ensure_mural_upload_access(db, url, current_user)
    elif prefix == "atividades":
        _ensure_atividade_upload_access(db, file_path.split("/", 1)[1] if "/" in file_path else "", current_user)
    elif prefix == "biblioteca":
        _ensure_biblioteca_upload_access(db, url, current_user)
    return _serve_upload(file_path)

app.include_router(auth.router,               prefix="/api/auth")
app.include_router(notas.router,        prefix="/api/notas")
app.include_router(frequencia.router,   prefix="/api/frequencia")
app.include_router(comunicados.router,  prefix="/api/comunicados")
app.include_router(chat.router,         prefix="/api/chat")
app.include_router(realtime.router,     prefix="/api/realtime")
app.include_router(biblioteca.router,   prefix="/api/biblioteca")
app.include_router(ranking.router,      prefix="/api/ranking")
app.include_router(calendario.router,   prefix="/api/calendario")
app.include_router(cronograma.router,   prefix="/api/cronograma")
app.include_router(laboratorios.router, prefix="/api/laboratorios")
app.include_router(admin.router,        prefix="/api/admin")
app.include_router(admin_global.router, prefix="/api/admin-global")
app.include_router(contracts.router,    prefix="/api/contracts")
app.include_router(coordenador.router,       prefix="/api/coordenador")
app.include_router(tarefas.router,           prefix="/api/tarefas")
app.include_router(conquistas.router,        prefix="/api/conquistas")
app.include_router(mural.router,             prefix="/api/mural")
app.include_router(atividades.router,        prefix="/api/atividades")
app.include_router(reunioes.router,          prefix="/api/reunioes")
app.include_router(diario.router,            prefix="/api/diario")
app.include_router(documentos.router,        prefix="/api/documentos")
app.include_router(risco.router,             prefix="/api/analytics")
app.include_router(push_notifications.router, prefix="/api/push")
app.include_router(saude.router,              prefix="/api/saude")
app.include_router(suporte.router,            prefix="/api/suporte")
app.include_router(transferencias.router,     prefix="/api/transferencias")
app.include_router(cantina.router,            prefix="/api/cantina")
app.include_router(alertas_router.router,      prefix="/api/alertas")


@app.get("/")
def root():
    return {"sistema": "ATLAS", "versao": "2.0.0", "status": "online"}


@app.get("/health")
# Alias sob /api: o frontend no Netlify so proxia /api/* ate o Render, e usa
# esta rota para "acordar" o backend (plano free) enquanto o login carrega.
@app.get("/api/health", include_in_schema=False)
def health():
    return {"status": "ok"}


@app.get("/health/db", include_in_schema=False)
def health_db(request: Request, db: Session = Depends(get_db)):
    # Publico apenas em DEV local. Em producao exige o mesmo segredo
    # compartilhado do endpoint de backup (X-Backup-Secret), para nao deixar
    # um endpoint anonimo capaz de martelar o banco/diferenciar falha de
    # infra vs banco disponivel para qualquer visitante.
    if not settings.debug_endpoints_enabled():
        segredo = settings.BACKUP_CRON_SECRET
        if not segredo or request.headers.get("x-backup-secret") != segredo:
            raise HTTPException(status_code=404, detail="Not Found")
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "ok"}
