from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, DeclarativeBase
from .config import settings
from pathlib import Path
if settings.database_url.startswith("sqlite:///"):
    db_path=settings.database_url.replace("sqlite:///","",1)
    if db_path != ":memory:": Path(db_path).parent.mkdir(parents=True, exist_ok=True)
engine=create_engine(settings.database_url, connect_args={"check_same_thread":False} if settings.database_url.startswith("sqlite") else {}, pool_pre_ping=True)
SessionLocal=sessionmaker(bind=engine, autoflush=False, autocommit=False)
class Base(DeclarativeBase): pass
def get_db():
    db=SessionLocal()
    try: yield db
    finally: db.close()

def ensure_schema():
    """Additive, idempotent schema upgrade (no Alembic in this release): adds columns introduced after v1.0.0."""
    from sqlalchemy import inspect, text
    insp = inspect(engine)
    if "agents" in insp.get_table_names():
        cols = {c["name"] for c in insp.get_columns("agents")}
        if "token_issued_at" not in cols:
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE agents ADD COLUMN token_issued_at TIMESTAMP"))
