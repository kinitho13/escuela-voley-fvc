from dotenv import dotenv_values

from configurar_supabase import guardar_configuracion


def test_guarda_conexion_supabase_sin_alterar_otras_variables(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "DATABASE_URL=sqlite:///base-anterior.db\nSECRET_KEY=clave-existente\n",
        encoding="utf-8",
    )

    guardar_configuracion(
        env_file,
        "pooler.example.supabase.com",
        "postgres.project-ref",
        5432,
        "contraseña con @ y espacios",
    )

    values = dotenv_values(env_file)
    assert values["SECRET_KEY"] == "clave-existente"
    assert values["POSTGRES_HOST"] == "pooler.example.supabase.com"
    assert values["POSTGRES_USER"] == "postgres.project-ref"
    assert values["POSTGRES_DB"] == "postgres"
    assert values["POSTGRES_PORT"] == "5432"
    assert values["POSTGRES_SSLMODE"] == "require"
    assert values["POSTGRES_PASSWORD"] == "contraseña con @ y espacios"
    assert values.get("DATABASE_URL") is None
    assert env_file.stat().st_mode & 0o777 == 0o600
