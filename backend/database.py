from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker, DeclarativeBase

from config import settings


DATABASE_URL = settings.DATABASE_URL


def _engine_kwargs() -> dict:
    """Configura o engine sem abrir conexões demais no banco em produção."""
    if DATABASE_URL.startswith("sqlite"):
        return {"connect_args": {"check_same_thread": False}, "echo": False}

    return {
        "echo": False,
        "pool_size": max(1, int(settings.DB_POOL_SIZE)),
        "max_overflow": max(0, int(settings.DB_MAX_OVERFLOW)),
        "pool_timeout": max(5, int(settings.DB_POOL_TIMEOUT)),
        "pool_recycle": max(300, int(settings.DB_POOL_RECYCLE)),
        "pool_pre_ping": bool(settings.DB_POOL_PRE_PING),
        "pool_use_lifo": True,
        "pool_reset_on_return": "rollback",
    }


engine = create_engine(DATABASE_URL, **_engine_kwargs())


# O SQLite nao aplica integridade referencial por padrao: sem isto, deletar uma
# linha referenciada deixa orfaos em vez de respeitar as FKs. Em Postgres (producao)
# as FKs ja sao aplicadas nativamente, entao o listener so age no SQLite.
if DATABASE_URL.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _enable_sqlite_fk(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
