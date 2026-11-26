from __future__ import annotations

from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.db.models import Base

_engine = None
SessionLocal = None


def _make_engine(url: str, schema: str | None = None):
    connect_args = {}
    if url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
        if url.startswith("sqlite:///") and not url.startswith("sqlite:///:memory:"):
            db_path = url.replace("sqlite:///", "", 1)
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    elif schema:
        connect_args["options"] = f"-csearch_path={schema},public"
    return create_engine(url, future=True, connect_args=connect_args)


def _ensure_schema(engine, schema: str) -> None:
    if engine.dialect.name != "postgresql":
        return
    quoted = schema.replace('"', "")
    with engine.begin() as conn:
        conn.execute(text(f'CREATE SCHEMA IF NOT EXISTS "{quoted}"'))
        conn.execute(text(f'SET search_path TO "{quoted}", public'))


def configure(url: str | None = None) -> None:
    global _engine, SessionLocal
    settings = get_settings()
    settings_url = url or settings.sqlalchemy_url()
    schema = None if settings_url.startswith("sqlite") else settings.db_schema
    _engine = _make_engine(settings_url, schema)
    if schema:
        _ensure_schema(_engine, schema)
    SessionLocal = sessionmaker(bind=_engine, autoflush=False, autocommit=False, future=True)


def get_engine():
    if _engine is None:
        configure()
    return _engine


def _run_alembic() -> None:
    from alembic import command
    from alembic.config import Config

    root = Path(__file__).resolve().parents[2]
    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "alembic"))
    cfg.set_main_option("sqlalchemy.url", get_settings().sqlalchemy_url())
    command.upgrade(cfg, "head")


def init_db() -> None:
    configure()
    engine = get_engine()
    if engine.dialect.name == "sqlite":
        Base.metadata.create_all(bind=engine)
        return
    _run_alembic()


def get_db():
    if SessionLocal is None:
        init_db()
    db: Session = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
