"""Conexion SQLAlchemy con PostgreSQL."""

from collections.abc import Iterator

from fastapi import Depends
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings


engine = create_engine(settings.database_url)
SessionLocal = sessionmaker(
    bind=engine,
    autocommit=False,
    autoflush=False,
)


def get_db() -> Iterator[Session]:
    """Abre una sesion de base de datos y la cierra siempre."""

    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
