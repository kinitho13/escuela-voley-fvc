from decimal import Decimal

from sqlalchemy import create_engine, inspect, text

from main import (
    actualizar_esquema_asistencias,
    actualizar_esquema_kits,
    actualizar_esquema_suscripciones,
)


def test_actualizar_esquema_suscripciones_guarda_precio_historico_y_es_idempotente():
    db_engine = create_engine("sqlite://")
    try:
        with db_engine.begin() as conexion:
            conexion.execute(text(
                "CREATE TABLE planes (id INTEGER PRIMARY KEY, precio NUMERIC(10, 2) NOT NULL, "
                "duracion_dias INTEGER NOT NULL)"
            ))
            conexion.execute(text(
                "CREATE TABLE suscripciones (id INTEGER PRIMARY KEY, plan_id INTEGER NOT NULL)"
            ))
            conexion.execute(text(
                "INSERT INTO planes (id, precio, duracion_dias) VALUES (1, 50000, 30)"
            ))
            conexion.execute(text("INSERT INTO suscripciones (id, plan_id) VALUES (1, 1)"))

        actualizar_esquema_suscripciones(db_engine)
        columnas = {
            columna["name"]
            for columna in inspect(db_engine).get_columns("suscripciones")
        }
        assert "precio_acordado" in columnas
        assert "duracion_acordada" in columnas

        with db_engine.begin() as conexion:
            condiciones_iniciales = conexion.execute(text(
                "SELECT precio_acordado, duracion_acordada FROM suscripciones WHERE id = 1"
            )).one()
            conexion.execute(text(
                "UPDATE planes SET precio = 75000, duracion_dias = 45 WHERE id = 1"
            ))

        actualizar_esquema_suscripciones(db_engine)
        with db_engine.begin() as conexion:
            condiciones_posteriores = conexion.execute(text(
                "SELECT precio_acordado, duracion_acordada FROM suscripciones WHERE id = 1"
            )).one()

        assert Decimal(str(condiciones_iniciales[0])) == Decimal("50000.00")
        assert condiciones_iniciales[1] == 30
        assert Decimal(str(condiciones_posteriores[0])) == Decimal("50000.00")
        assert condiciones_posteriores[1] == 30
    finally:
        db_engine.dispose()


def test_actualizar_esquema_asistencias_agrega_sesion_id_y_es_idempotente():
    db_engine = create_engine("sqlite://")
    try:
        with db_engine.begin() as conexion:
            conexion.execute(text(
                "CREATE TABLE asistencias (id INTEGER PRIMARY KEY, alumno_id INTEGER, "
                "fecha DATE, presente BOOLEAN)"
            ))

        actualizar_esquema_asistencias(db_engine)
        columnas = {
            columna["name"]
            for columna in inspect(db_engine).get_columns("asistencias")
        }
        assert "sesion_id" in columnas

        actualizar_esquema_asistencias(db_engine)
        assert "sesion_id" in {
            columna["name"]
            for columna in inspect(db_engine).get_columns("asistencias")
        }
    finally:
        db_engine.dispose()


def test_actualizar_esquema_kits_agrega_contenido_y_es_idempotente():
    db_engine = create_engine("sqlite://")
    try:
        with db_engine.begin() as conexion:
            conexion.execute(text(
                "CREATE TABLE kits_deportivos (id INTEGER PRIMARY KEY, tipo VARCHAR(10), "
                "nombre VARCHAR(80), precio NUMERIC(10, 2), activo BOOLEAN)"
            ))

        actualizar_esquema_kits(db_engine)
        columnas = {
            columna["name"]
            for columna in inspect(db_engine).get_columns("kits_deportivos")
        }
        assert "contenido" in columnas

        actualizar_esquema_kits(db_engine)
        assert "contenido" in {
            columna["name"]
            for columna in inspect(db_engine).get_columns("kits_deportivos")
        }
    finally:
        db_engine.dispose()
