import os
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.engine import URL, make_url
from sqlalchemy.orm import declarative_base, sessionmaker
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().with_name(".env"), override=False)

DATABASE_URL = os.getenv("DATABASE_URL")
postgres_keys = ("POSTGRES_HOST", "POSTGRES_USER", "POSTGRES_PASSWORD", "POSTGRES_DB")
APP_ENV = os.getenv("APP_ENV", "development").strip().lower()


def asegurar_tls_postgresql(database_url, app_env: str):
    url = make_url(database_url)
    if app_env != "production" or url.get_backend_name() != "postgresql":
        return url

    sslmode = url.query.get("sslmode")
    if sslmode is None:
        return url.update_query_dict({"sslmode": "require"})
    if sslmode.lower() not in {"require", "verify-ca", "verify-full"}:
        raise RuntimeError(
            "La conexión PostgreSQL de producción debe exigir TLS "
            "(sslmode=require, verify-ca o verify-full)."
        )
    return url


if not DATABASE_URL and any(key in os.environ for key in postgres_keys):
    missing_keys = [key for key in postgres_keys if not os.getenv(key)]
    if missing_keys:
        raise RuntimeError(f"Faltan variables de conexión PostgreSQL: {', '.join(missing_keys)}")
    sslmode = os.getenv("POSTGRES_SSLMODE", "").strip().lower()
    if not sslmode:
        sslmode = "require" if APP_ENV == "production" else "disable"
    DATABASE_URL = URL.create(
        "postgresql+psycopg2",
        username=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        host=os.environ["POSTGRES_HOST"],
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        database=os.environ["POSTGRES_DB"],
        query={"sslmode": sslmode},
    )
elif not DATABASE_URL:
    if APP_ENV == "production":
        raise RuntimeError(
            "La producción requiere DATABASE_URL o las variables POSTGRES_*; "
            "no se permite iniciar usando SQLite local."
        )
    DATABASE_URL = URL.create(
        "sqlite",
        database=str(Path(__file__).resolve().with_name("voley.db")),
    )

DATABASE_URL = asegurar_tls_postgresql(DATABASE_URL, APP_ENV)

if APP_ENV == "production" and str(DATABASE_URL).lower().startswith("sqlite"):
    raise RuntimeError("La producción requiere PostgreSQL; SQLite local no es persistente.")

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
