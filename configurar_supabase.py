from getpass import getpass
import os
from pathlib import Path

from dotenv import set_key, unset_key
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import SQLAlchemyError


ENV_FILE = Path(__file__).resolve().with_name(".env")


def guardar_configuracion(env_file, host, user, port, password):
    config = {
        "POSTGRES_HOST": host,
        "POSTGRES_USER": user,
        "POSTGRES_DB": "postgres",
        "POSTGRES_PORT": str(port),
        "POSTGRES_SSLMODE": "require",
        "POSTGRES_PASSWORD": password,
    }
    for key, value in config.items():
        set_key(str(env_file), key, value, quote_mode="always")
    unset_key(str(env_file), "DATABASE_URL")
    os.chmod(env_file, 0o600)


def comprobar_conexion(host, user, port, password):
    url = URL.create(
        "postgresql+psycopg2",
        username=user,
        password=password,
        host=host,
        port=port,
        database="postgres",
        query={"sslmode": "require"},
    )
    connection_engine = create_engine(url, pool_pre_ping=True)
    try:
        with connection_engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError as error:
        raise SystemExit(
            f"No se pudo validar la conexión a Supabase ({type(error).__name__}). "
            "Revisa Host, User, puerto y contraseña en Supabase."
        ) from error
    finally:
        connection_engine.dispose()


def main():
    host = input("Host Session pooler (solo el nombre del servidor): ").strip()
    user = input("User Session pooler: ").strip()
    port_text = input("Puerto Session pooler [5432]: ").strip() or "5432"
    if not host or any(char in host for char in "/:@ \t\r\n"):
        raise SystemExit("Host inválido; escribe solo el nombre del servidor.")
    if not user or any(char.isspace() for char in user):
        raise SystemExit("Usuario inválido.")
    try:
        port = int(port_text)
    except ValueError as error:
        raise SystemExit("El puerto debe ser un número.") from error
    if not 1 <= port <= 65535:
        raise SystemExit("El puerto debe estar entre 1 y 65535.")

    password = getpass("Contraseña de la base de datos Supabase: ")
    if not password.strip() or "\n" in password or "\r" in password:
        raise SystemExit("La contraseña no puede estar vacía ni contener saltos de línea.")

    confirmation = getpass("Confirma la contraseña: ")
    if password != confirmation:
        raise SystemExit("Las contraseñas no coinciden; no se modificó la configuración.")

    print("Validando conexión segura con Supabase...")
    comprobar_conexion(host, user, port, password)
    guardar_configuracion(ENV_FILE, host, user, port, password)
    print("Configuración de Supabase guardada en .env con permisos privados.")
    print("La conexión funciona; la contraseña no se mostró ni se imprimió.")


if __name__ == "__main__":
    main()
