import os
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.orm import declarative_base, sessionmaker
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().with_name(".env"), override=False)

DATABASE_URL = os.getenv("DATABASE_URL")
postgres_keys = ("POSTGRES_HOST", "POSTGRES_USER", "POSTGRES_PASSWORD", "POSTGRES_DB")

if not DATABASE_URL and any(key in os.environ for key in postgres_keys):
    missing_keys = [key for key in postgres_keys if not os.getenv(key)]
    if missing_keys:
        raise RuntimeError(f"Faltan variables de conexión PostgreSQL: {', '.join(missing_keys)}")
    DATABASE_URL = URL.create(
        "postgresql+psycopg2",
        username=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        host=os.environ["POSTGRES_HOST"],
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        database=os.environ["POSTGRES_DB"],
        query={"sslmode": os.getenv("POSTGRES_SSLMODE", "require")},
    )
elif not DATABASE_URL:
    DATABASE_URL = URL.create(
        "sqlite",
        database=str(Path(__file__).resolve().with_name("voley.db")),
    )

connect_args = {}
if str(DATABASE_URL).startswith("sqlite"):
    connect_args = {"check_same_thread": False}

engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
