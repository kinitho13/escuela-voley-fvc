from decimal import Decimal

from sqlalchemy import create_engine, inspect, text

from main import (
    actualizar_esquema_asistencias,
    actualizar_documento_alumno_opcional,
    actualizar_esquema_kits,
    actualizar_esquema_numero_pago,
    actualizar_esquema_seguimiento_kits,
    actualizar_esquema_suspension_mora,
    actualizar_esquema_acceso_ficha_incompleta,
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
        assert "categoria_producto" in columnas
        assert "imagen_contenido" in columnas
        assert "imagen_tipo" in columnas

        actualizar_esquema_kits(db_engine)
        assert {
            "contenido",
            "categoria_producto",
            "imagen_contenido",
            "imagen_tipo",
        }.issubset({
            columna["name"]
            for columna in inspect(db_engine).get_columns("kits_deportivos")
        })
    finally:
        db_engine.dispose()


def test_actualizar_esquema_seguimiento_kits_agrega_entrega_y_es_idempotente():
    db_engine = create_engine("sqlite://")
    try:
        with db_engine.begin() as conexion:
            conexion.execute(text(
                "CREATE TABLE solicitudes_kit (id INTEGER PRIMARY KEY, estado VARCHAR(20))"
            ))
            conexion.execute(text(
                "INSERT INTO solicitudes_kit (id, estado) VALUES (1, 'Aprobada')"
            ))

        actualizar_esquema_seguimiento_kits(db_engine)
        columnas = {
            columna["name"]
            for columna in inspect(db_engine).get_columns("solicitudes_kit")
        }
        assert {"entregado", "fecha_entrega", "entregado_por"}.issubset(columnas)
        with db_engine.connect() as conexion:
            assert not conexion.execute(text(
                "SELECT entregado FROM solicitudes_kit WHERE id = 1"
            )).scalar_one()

        actualizar_esquema_seguimiento_kits(db_engine)
        assert {"entregado", "fecha_entrega", "entregado_por"}.issubset({
            columna["name"]
            for columna in inspect(db_engine).get_columns("solicitudes_kit")
        })
    finally:
        db_engine.dispose()


def test_actualizar_esquema_agrega_marca_de_suspension_por_mora():
    db_engine = create_engine("sqlite://")
    try:
        with db_engine.begin() as conexion:
            conexion.execute(text(
                "CREATE TABLE usuarios (id INTEGER PRIMARY KEY, activo BOOLEAN)"
            ))
            conexion.execute(text("INSERT INTO usuarios (id, activo) VALUES (1, TRUE)"))

        actualizar_esquema_suspension_mora(db_engine)
        actualizar_esquema_suspension_mora(db_engine)

        with db_engine.connect() as conexion:
            marca = conexion.execute(text(
                "SELECT desactivado_por_mora FROM usuarios WHERE id = 1"
            )).scalar_one()
        assert not marca
    finally:
        db_engine.dispose()


def test_migrar_marca_de_acceso_por_ficha_incompleta():
    db_engine = create_engine("sqlite://")
    try:
        with db_engine.begin() as conexion:
            conexion.execute(text(
                "CREATE TABLE usuarios (id INTEGER PRIMARY KEY, activo BOOLEAN)"
            ))
            conexion.execute(text("INSERT INTO usuarios (id, activo) VALUES (1, TRUE)"))

        actualizar_esquema_acceso_ficha_incompleta(db_engine)
        actualizar_esquema_acceso_ficha_incompleta(db_engine)

        with db_engine.connect() as conexion:
            fila = conexion.execute(text(
                "SELECT activo, desactivado_por_ficha_incompleta "
                "FROM usuarios WHERE id = 1"
            )).one()
        assert fila == (1, 0)
    finally:
        db_engine.dispose()


def test_migrar_documento_de_alumno_a_opcional_preserva_datos_e_indices():
    db_engine = create_engine("sqlite://")
    try:
        with db_engine.connect() as conexion:
            conexion.exec_driver_sql("PRAGMA foreign_keys=ON")
            conexion.commit()
        with db_engine.begin() as conexion:
            conexion.execute(text(
                "CREATE TABLE alumnos (id INTEGER PRIMARY KEY, "
                "documento VARCHAR(20) NOT NULL, nombre_completo VARCHAR(120) NOT NULL)"
            ))
            conexion.execute(text(
                "CREATE UNIQUE INDEX ix_alumnos_documento ON alumnos (documento)"
            ))
            conexion.execute(text(
                "CREATE TABLE asistencias (id INTEGER PRIMARY KEY, alumno_id INTEGER "
                "NOT NULL REFERENCES alumnos(id))"
            ))
            conexion.execute(text(
                "INSERT INTO alumnos (id, documento, nombre_completo) "
                "VALUES (1, '100', 'Deportista existente')"
            ))
            conexion.execute(text(
                "INSERT INTO asistencias (id, alumno_id) VALUES (1, 1)"
            ))

        actualizar_documento_alumno_opcional(db_engine)
        actualizar_documento_alumno_opcional(db_engine)

        assert next(
            columna["nullable"]
            for columna in inspect(db_engine).get_columns("alumnos")
            if columna["name"] == "documento"
        )
        with db_engine.begin() as conexion:
            conexion.execute(text(
                "INSERT INTO alumnos (id, documento, nombre_completo) "
                "VALUES (2, NULL, 'Ficha pendiente uno'), (3, NULL, 'Ficha pendiente dos')"
            ))
            documento_existente = conexion.execute(text(
                "SELECT documento FROM alumnos WHERE id = 1"
            )).scalar_one()
            alumno_asistencia = conexion.execute(text(
                "SELECT alumno_id FROM asistencias WHERE id = 1"
            )).scalar_one()
            indices = inspect(db_engine).get_indexes("alumnos")

        assert documento_existente == "100"
        assert alumno_asistencia == 1
        assert any(indice["name"] == "ix_alumnos_documento" for indice in indices)
        with db_engine.connect() as conexion:
            assert conexion.exec_driver_sql("PRAGMA foreign_key_check").first() is None
    finally:
        db_engine.dispose()


def test_actualizar_esquema_agrega_numero_de_pago_por_defecto():
    db_engine = create_engine("sqlite://")
    try:
        with db_engine.begin() as conexion:
            conexion.execute(text(
                "CREATE TABLE configuracion_pagos (id INTEGER PRIMARY KEY)"
            ))

        actualizar_esquema_numero_pago(db_engine)
        with db_engine.begin() as conexion:
            conexion.execute(text("INSERT INTO configuracion_pagos (id) VALUES (1)"))
        actualizar_esquema_numero_pago(db_engine)

        with db_engine.connect() as conexion:
            numero = conexion.execute(text(
                "SELECT numero_pago FROM configuracion_pagos WHERE id = 1"
            )).scalar_one()
        assert numero == "3143449998"
    finally:
        db_engine.dispose()
