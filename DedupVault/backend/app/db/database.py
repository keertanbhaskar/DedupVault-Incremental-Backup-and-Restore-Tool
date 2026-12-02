
import os
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker


# Get the backend directory
BASE_DIR = Path(__file__).resolve().parents[2]

# Read the production database URL if configured.
DATABASE_URL = os.getenv("DEDUPVAULT_DATABASE_URL")

if DATABASE_URL:
    # Normalize PostgreSQL URLs for psycopg 3.
    if DATABASE_URL.startswith("postgres://"):
        DATABASE_URL = DATABASE_URL.replace(
            "postgres://",
            "postgresql+psycopg://",
            1,
        )
    elif DATABASE_URL.startswith("postgresql://"):
        DATABASE_URL = DATABASE_URL.replace(
            "postgresql://",
            "postgresql+psycopg://",
            1,
        )
else:
    # Local development fallback: SQLite
    DATABASE_PATH = BASE_DIR / "dedupvault.db"
    DATABASE_URL = f"sqlite:///{DATABASE_PATH.as_posix()}"


# Configure database connections
connect_args = (
    {"check_same_thread": False}
    if DATABASE_URL.startswith("sqlite")
    else {}
)

engine = create_engine(
    DATABASE_URL,
    connect_args=connect_args,
    pool_pre_ping=True,
)

# Create database sessions
SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)


# Base class for all database models
class Base(DeclarativeBase):
    pass


# Dependency for database sessions
def get_db():
    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()
