from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base
from app.core.config import settings

SQLALCHEMY_DATABASE_URL = settings.assemble_db_connection()

if (
    settings.ENVIRONMENT.lower() in {"production", "prod"}
    and SQLALCHEMY_DATABASE_URL.lower().startswith("sqlite")
):
    raise RuntimeError(
        "Production must use the shared PostgreSQL database; SQLite is only supported for local development and tests."
    )

# Do not silently replace a failed PostgreSQL configuration with an empty
# in-memory SQLite database. That made /health look successful while all real
# application tables (profiles, locations, tickets, etc.) were missing.
engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    pool_pre_ping=True,
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

# Dependency for FastAPI routes
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
