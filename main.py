import logging
import os
from pathlib import Path
from urllib.parse import urlsplit

from fastapi.staticfiles import StaticFiles
from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session
from sqlalchemy import MetaData, Table, inspect, text

from database import engine, Base, get_db, SessionLocal
from routers import alumnos, planes, suscripciones, pagos, asistencias, reportes, auth, usuarios, respaldos, evaluaciones, sesiones, inscripciones, finanzas, kits, horas_coach, diagnostico_brevo
import models

STATIC_DIR = Path(__file__).resolve().parent / "static"
logger = logging.getLogger(__name__)
APP_ENV = os.getenv("APP_ENV", "development").strip().lower()

# 1. Crear tablas automáticamente si no existen
Base.metadata.create_all(bind=engine)


def garantizar_administrador_activo():
    with SessionLocal() as db:
        usuario_existente = db.query(models.UsuarioModel.id).first()
        if usuario_existente and db.get(models.InitialAdminSetupModel, 1) is None:
            try:
                db.add(models.InitialAdminSetupModel(id=1))
                db.commit()
            except IntegrityError:
                db.rollback()
        administrador = db.query(models.UsuarioModel.id).filter(
            models.UsuarioModel.rol == "administrador",
            models.UsuarioModel.activo.is_(True),
        ).first()
        if administrador:
            return
        primer_usuario_activo = db.query(models.UsuarioModel).filter(
            models.UsuarioModel.activo.is_(True)
        ).order_by(models.UsuarioModel.id).first()
        if primer_usuario_activo:
            primer_usuario_activo.rol = "administrador"
            db.commit()


garantizar_administrador_activo()


def actualizar_esquema_pagos():
    if "pagos" not in inspect(engine).get_table_names():
        return

    columnas = {columna["name"] for columna in inspect(engine).get_columns("pagos")}
    with engine.begin() as conexion:
        for columna in ("plan_id", "periodo_inicio", "periodo_fin"):
            if columna not in columnas:
                tipo = "INTEGER" if columna == "plan_id" else "DATE"
                conexion.execute(text(f"ALTER TABLE pagos ADD COLUMN {columna} {tipo}"))
        conexion.execute(text("""
            UPDATE pagos
            SET periodo_inicio = (
                    SELECT fecha_inicio FROM suscripciones
                    WHERE suscripciones.id = pagos.suscripcion_id
                ),
                periodo_fin = (
                    SELECT fecha_fin FROM suscripciones
                    WHERE suscripciones.id = pagos.suscripcion_id
                ),
                plan_id = (
                    SELECT plan_id FROM suscripciones
                    WHERE suscripciones.id = pagos.suscripcion_id
                )
            WHERE periodo_inicio IS NULL OR periodo_fin IS NULL OR plan_id IS NULL
        """))


actualizar_esquema_pagos()


def actualizar_esquema_suscripciones(db_engine=engine):
    tablas = set(inspect(db_engine).get_table_names())
    if not {"planes", "suscripciones"}.issubset(tablas):
        return

    columnas = {
        columna["name"]
        for columna in inspect(db_engine).get_columns("suscripciones")
    }
    with db_engine.begin() as conexion:
        if "precio_acordado" not in columnas:
            conexion.execute(text(
                "ALTER TABLE suscripciones ADD COLUMN precio_acordado NUMERIC(10, 2)"
            ))
        if "duracion_acordada" not in columnas:
            conexion.execute(text(
                "ALTER TABLE suscripciones ADD COLUMN duracion_acordada INTEGER"
            ))
        conexion.execute(text("""
            UPDATE suscripciones
            SET precio_acordado = COALESCE(precio_acordado, (
                    SELECT precio FROM planes
                    WHERE planes.id = suscripciones.plan_id
                )),
                duracion_acordada = COALESCE(duracion_acordada, (
                    SELECT duracion_dias FROM planes
                    WHERE planes.id = suscripciones.plan_id
                ))
            WHERE precio_acordado IS NULL OR duracion_acordada IS NULL
        """))


actualizar_esquema_suscripciones()


def actualizar_esquema_corte_suscripcion(db_engine=engine):
    if "suscripciones" not in inspect(db_engine).get_table_names():
        return
    columnas = {
        columna["name"]
        for columna in inspect(db_engine).get_columns("suscripciones")
    }
    with db_engine.begin() as conexion:
        if "corte_dia" not in columnas:
            conexion.execute(text("ALTER TABLE suscripciones ADD COLUMN corte_dia INTEGER"))
        if "recargo_extemporaneo" not in columnas:
            conexion.execute(text(
                "ALTER TABLE suscripciones ADD COLUMN recargo_extemporaneo NUMERIC(10, 2) NOT NULL DEFAULT 0"
            ))


actualizar_esquema_corte_suscripcion()


def actualizar_esquema_control_coaches(db_engine=engine):
    tablas = set(inspect(db_engine).get_table_names())
    with db_engine.begin() as conexion:
        if "usuarios" in tablas:
            columnas = {columna["name"] for columna in inspect(db_engine).get_columns("usuarios")}
            if "valor_hora" not in columnas:
                conexion.execute(text(
                    "ALTER TABLE usuarios ADD COLUMN valor_hora NUMERIC(10, 2) NOT NULL DEFAULT 0"
                ))
        if "sesiones_clase" in tablas:
            columnas = {columna["name"] for columna in inspect(db_engine).get_columns("sesiones_clase")}
            if "coach_id" not in columnas:
                conexion.execute(text(
                    "ALTER TABLE sesiones_clase ADD COLUMN coach_id INTEGER"
                ))
            if "duracion_minutos" not in columnas:
                conexion.execute(text(
                    "ALTER TABLE sesiones_clase ADD COLUMN duracion_minutos INTEGER NOT NULL DEFAULT 60"
                ))
        if "asistencias" in tablas:
            columnas = {columna["name"] for columna in inspect(db_engine).get_columns("asistencias")}
            if "coach_id" not in columnas:
                conexion.execute(text(
                    "ALTER TABLE asistencias ADD COLUMN coach_id INTEGER"
                ))
        if "horas_trabajadas_coach" in tablas:
            columnas = {columna["name"] for columna in inspect(db_engine).get_columns("horas_trabajadas_coach")}
            if "sesion_id" not in columnas:
                conexion.execute(text(
                    "ALTER TABLE horas_trabajadas_coach ADD COLUMN sesion_id INTEGER"
                ))


actualizar_esquema_control_coaches()


def actualizar_esquema_token_version(db_engine=engine):
    if "usuarios" not in inspect(db_engine).get_table_names():
        return
    columnas = {
        columna["name"]
        for columna in inspect(db_engine).get_columns("usuarios")
    }
    if "token_version" not in columnas:
        with db_engine.begin() as conexion:
            conexion.execute(text(
                "ALTER TABLE usuarios ADD COLUMN token_version INTEGER NOT NULL DEFAULT 0"
            ))


actualizar_esquema_token_version()


def actualizar_esquema_suspension_mora(db_engine=engine):
    if "usuarios" not in inspect(db_engine).get_table_names():
        return
    columnas = {
        columna["name"]
        for columna in inspect(db_engine).get_columns("usuarios")
    }
    if "desactivado_por_mora" not in columnas:
        with db_engine.begin() as conexion:
            conexion.execute(text(
                "ALTER TABLE usuarios ADD COLUMN desactivado_por_mora BOOLEAN NOT NULL DEFAULT FALSE"
            ))


actualizar_esquema_suspension_mora()


def actualizar_esquema_acceso_ficha_incompleta(db_engine=engine):
    if "usuarios" not in inspect(db_engine).get_table_names():
        return
    columnas = {
        columna["name"]
        for columna in inspect(db_engine).get_columns("usuarios")
    }
    if "desactivado_por_ficha_incompleta" not in columnas:
        with db_engine.begin() as conexion:
            conexion.execute(text(
                "ALTER TABLE usuarios ADD COLUMN "
                "desactivado_por_ficha_incompleta BOOLEAN NOT NULL DEFAULT FALSE"
            ))


actualizar_esquema_acceso_ficha_incompleta()


def actualizar_esquema_evaluaciones(db_engine=engine):
    if "evaluaciones" not in inspect(db_engine).get_table_names():
        return
    columnas = {columna["name"] for columna in inspect(db_engine).get_columns("evaluaciones")}
    campos = {"recepcion", "voleo", "saque", "remate", "bloqueo", "fisico"}
    if not campos.issubset(columnas):
        return
    with db_engine.begin() as conexion:
        for campo in campos:
            conexion.execute(text(
                f'UPDATE evaluaciones SET "{campo}" = CASE '
                f'WHEN "{campo}" BETWEEN 1 AND 10 THEN "{campo}" * 10 '
                f'ELSE "{campo}" END '
                f'WHERE "{campo}" IS NOT NULL'
            ))


actualizar_esquema_evaluaciones()


def actualizar_esquema_comprobantes():
    tablas = set(inspect(engine).get_table_names())
    with engine.begin() as conexion:
        if "configuracion_pagos" in tablas:
            columnas = {columna["name"] for columna in inspect(engine).get_columns("configuracion_pagos")}
            if "enlace_wompi" not in columnas:
                conexion.execute(text("ALTER TABLE configuracion_pagos ADD COLUMN enlace_wompi VARCHAR(255)"))
            conexion.execute(
                text("""
                    UPDATE configuracion_pagos
                    SET enlace_wompi = :enlace
                    WHERE enlace_wompi IS NULL OR enlace_wompi = ''
                """),
                {"enlace": "https://checkout.wompi.co/l/VPOS_iDA50u"},
            )
        if "solicitudes_pago" in tablas:
            columnas = {columna["name"] for columna in inspect(engine).get_columns("solicitudes_pago")}
            if "medio_pago" not in columnas:
                conexion.execute(text(
                    "ALTER TABLE solicitudes_pago ADD COLUMN medio_pago VARCHAR(50) NOT NULL DEFAULT 'Transferencia'"
                ))


actualizar_esquema_comprobantes()


def actualizar_esquema_numero_pago(db_engine=engine):
    if "configuracion_pagos" not in inspect(db_engine).get_table_names():
        return
    columnas = {
        columna["name"]
        for columna in inspect(db_engine).get_columns("configuracion_pagos")
    }
    if "numero_pago" not in columnas:
        with db_engine.begin() as conexion:
            conexion.execute(text(
                "ALTER TABLE configuracion_pagos ADD COLUMN numero_pago VARCHAR(20) NOT NULL DEFAULT '3143449998'"
            ))


actualizar_esquema_numero_pago()


def actualizar_esquema_transacciones_wompi(db_engine=engine):
    tablas = set(inspect(db_engine).get_table_names())
    if "transacciones_wompi" not in tablas:
        return

    columnas = {
        columna["name"]
        for columna in inspect(db_engine).get_columns("transacciones_wompi")
    }
    dialecto = db_engine.dialect.name
    tipos_fecha = {
        "postgresql": "TIMESTAMP WITH TIME ZONE",
        "sqlite": "DATETIME",
    }
    if dialecto not in tipos_fecha:
        raise RuntimeError(f"No se puede migrar transacciones Wompi en {dialecto}.")

    with db_engine.begin() as conexion:
        if "vence_en" not in columnas:
            conexion.execute(text(
                f"ALTER TABLE transacciones_wompi ADD COLUMN vence_en {tipos_fecha[dialecto]}"
            ))
        if dialecto == "postgresql":
            conexion.execute(text("""
                UPDATE transacciones_wompi
                SET vence_en = creado_en + INTERVAL '30 minutes'
                WHERE vence_en IS NULL
            """))
            conexion.execute(text(
                "ALTER TABLE transacciones_wompi ALTER COLUMN vence_en SET NOT NULL"
            ))
        else:
            conexion.execute(text("""
                UPDATE transacciones_wompi
                SET vence_en = datetime(creado_en, '+30 minutes')
                WHERE vence_en IS NULL
            """))


actualizar_esquema_transacciones_wompi()


def actualizar_avatar_alumnos(db_engine=engine):
    tablas = set(inspect(db_engine).get_table_names())
    if "alumnos" not in tablas:
        return
    columnas = {columna["name"] for columna in inspect(db_engine).get_columns("alumnos")}
    if "avatar_url" not in columnas:
        with db_engine.begin() as conexion:
            conexion.execute(text("ALTER TABLE alumnos ADD COLUMN avatar_url VARCHAR(255)"))


actualizar_avatar_alumnos()


def actualizar_documento_alumno_opcional(db_engine=engine):
    if "alumnos" not in inspect(db_engine).get_table_names():
        return
    documento = next(
        (
            columna
            for columna in inspect(db_engine).get_columns("alumnos")
            if columna["name"] == "documento"
        ),
        None,
    )
    if documento is None or documento["nullable"]:
        return

    if db_engine.dialect.name == "postgresql":
        with db_engine.begin() as conexion:
            conexion.execute(text(
                "ALTER TABLE alumnos ALTER COLUMN documento DROP NOT NULL"
            ))
        return

    if db_engine.dialect.name != "sqlite":
        raise RuntimeError(
            f"No se puede permitir documento pendiente en {db_engine.dialect.name}."
        )

    tabla = Table("alumnos", MetaData(), autoload_with=db_engine)
    temporal = tabla.to_metadata(MetaData(), name="alumnos_documento_opcional")
    temporal.c.documento.nullable = True
    temporal.indexes.clear()
    preparador = db_engine.dialect.identifier_preparer
    columnas = ", ".join(preparador.quote(columna.name) for columna in tabla.columns)

    with db_engine.connect() as conexion:
        objetos = conexion.execute(text(
            "SELECT sql FROM sqlite_master "
            "WHERE tbl_name = 'alumnos' AND type IN ('index', 'trigger') "
            "AND sql IS NOT NULL"
        )).scalars().all()
        foreign_keys = bool(conexion.exec_driver_sql("PRAGMA foreign_keys").scalar())
        conexion.commit()
        if foreign_keys:
            conexion.exec_driver_sql("PRAGMA foreign_keys=OFF")
            conexion.commit()
        try:
            with conexion.begin():
                temporal.create(conexion)
                conexion.exec_driver_sql(
                    f"INSERT INTO alumnos_documento_opcional ({columnas}) "
                    f"SELECT {columnas} FROM alumnos"
                )
                conexion.exec_driver_sql("DROP TABLE alumnos")
                conexion.exec_driver_sql(
                    "ALTER TABLE alumnos_documento_opcional RENAME TO alumnos"
                )
                for objeto in objetos:
                    conexion.exec_driver_sql(objeto)
        finally:
            if foreign_keys:
                conexion.exec_driver_sql("PRAGMA foreign_keys=ON")
                conexion.commit()

    with db_engine.connect() as conexion:
        violacion = conexion.exec_driver_sql("PRAGMA foreign_key_check").first()
        if violacion:
            raise RuntimeError(
                "La migración de documento opcional dejó referencias inválidas "
                "en la tabla alumnos."
            )


actualizar_documento_alumno_opcional()


def actualizar_esquema_asistencias(db_engine=engine):
    tablas = set(inspect(db_engine).get_table_names())
    if "asistencias" not in tablas:
        return
    columnas = {
        columna["name"]
        for columna in inspect(db_engine).get_columns("asistencias")
    }
    if "sesion_id" not in columnas:
        with db_engine.begin() as conexion:
            conexion.execute(text("ALTER TABLE asistencias ADD COLUMN sesion_id INTEGER"))


actualizar_esquema_asistencias()


def actualizar_esquema_kits(db_engine=engine):
    if "kits_deportivos" not in inspect(db_engine).get_table_names():
        return
    columnas = {
        columna["name"]
        for columna in inspect(db_engine).get_columns("kits_deportivos")
    }
    with db_engine.begin() as conexion:
        if "contenido" not in columnas:
            conexion.execute(text("ALTER TABLE kits_deportivos ADD COLUMN contenido TEXT"))
        if "categoria_producto" not in columnas:
            conexion.execute(text(
                "ALTER TABLE kits_deportivos ADD COLUMN categoria_producto VARCHAR(30) NOT NULL DEFAULT 'Kit'"
            ))
        dialecto = db_engine.dialect.name
        if "imagen_contenido" not in columnas:
            tipos_binarios = {"postgresql": "BYTEA", "sqlite": "BLOB"}
            if dialecto not in tipos_binarios:
                raise RuntimeError(f"No se puede migrar imágenes de kits en {dialecto}.")
            conexion.execute(text(
                f"ALTER TABLE kits_deportivos ADD COLUMN imagen_contenido {tipos_binarios[dialecto]}"
            ))
        if "imagen_tipo" not in columnas:
            conexion.execute(text(
                "ALTER TABLE kits_deportivos ADD COLUMN imagen_tipo VARCHAR(50)"
            ))


actualizar_esquema_kits()


def actualizar_esquema_seguimiento_kits(db_engine=engine):
    if "solicitudes_kit" not in inspect(db_engine).get_table_names():
        return
    columnas = {
        columna["name"]
        for columna in inspect(db_engine).get_columns("solicitudes_kit")
    }
    dialecto = db_engine.dialect.name
    tipos_fecha = {"postgresql": "TIMESTAMP WITH TIME ZONE", "sqlite": "DATETIME"}
    if dialecto not in tipos_fecha:
        raise RuntimeError(f"No se puede migrar el seguimiento de kits en {dialecto}.")
    with db_engine.begin() as conexion:
        if "entregado" not in columnas:
            conexion.execute(text(
                "ALTER TABLE solicitudes_kit ADD COLUMN entregado BOOLEAN NOT NULL DEFAULT FALSE"
            ))
        if "fecha_entrega" not in columnas:
            conexion.execute(text(
                f"ALTER TABLE solicitudes_kit ADD COLUMN fecha_entrega {tipos_fecha[dialecto]}"
            ))
        if "entregado_por" not in columnas:
            conexion.execute(text(
                "ALTER TABLE solicitudes_kit ADD COLUMN entregado_por INTEGER"
            ))


actualizar_esquema_seguimiento_kits()


def actualizar_categorias_alumnos(db_engine=engine):
    tablas = set(inspect(db_engine).get_table_names())
    if "alumnos" not in tablas:
        return

    columnas = {columna["name"] for columna in inspect(db_engine).get_columns("alumnos")}
    if "sexo" not in columnas:
        with db_engine.begin() as conexion:
            conexion.execute(text("ALTER TABLE alumnos ADD COLUMN sexo VARCHAR(20)"))

    from categorias import categoria_por_edad_sexo, sexo_desde_categoria

    with SessionLocal() as db:
        for alumno in db.query(models.AlumnoModel).all():
            sexo = alumno.sexo or sexo_desde_categoria(alumno.categoria)
            if sexo:
                alumno.sexo = sexo
            categoria = categoria_por_edad_sexo(alumno.fecha_nacimiento, sexo)
            if categoria:
                alumno.categoria = categoria
        db.commit()


actualizar_categorias_alumnos()

kits.inicializar_productos_kits()
with SessionLocal() as db:
    finanzas.sincronizar_ingresos_historicos(db)

# 2. Instanciar la aplicación FastAPI
app = FastAPI(
    title="FVC Volleyball Club Noeud Sportif",
    description="API backend modular para control de asistencias, pagos y suscripciones",
    version="2.0.0",
    docs_url=None if APP_ENV == "production" else "/docs",
    redoc_url=None if APP_ENV == "production" else "/redoc",
    openapi_url=None if APP_ENV == "production" else "/openapi.json",
)

origenes_permitidos = []
if APP_ENV != "production":
    origenes_permitidos.extend([
        "http://localhost",
        "http://localhost:3000",
        "http://localhost:5173",
        "http://127.0.0.1:8000",
    ])
for url_configurada in (
    os.getenv("APP_PUBLIC_URL", ""),
    os.getenv("RENDER_EXTERNAL_URL", ""),
):
    parsed_url = urlsplit(url_configurada.strip())
    if parsed_url.scheme in {"http", "https"} and parsed_url.netloc:
        origen = f"{parsed_url.scheme}://{parsed_url.netloc}"
        if origen not in origenes_permitidos:
            origenes_permitidos.append(origen)

app.add_middleware(
    CORSMiddleware,
    allow_origins=origenes_permitidos,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["Authorization", "Content-Type", "Accept"],
)


@app.middleware("http")
async def no_cachear_respuestas_dinamicas(request, call_next):
    response = await call_next(request)
    if request.url.path in {"/login", "/app", "/inscribirme", "/service-worker.js"}:
        response.headers["Cache-Control"] = "no-cache"
    elif not request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "private, no-store"
        response.headers["Pragma"] = "no-cache"
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    return response


# 4. Registrar los módulos (routers)
app.include_router(alumnos.router)
app.include_router(planes.router)
app.include_router(suscripciones.router)
app.include_router(suscripciones.portal_router)
app.include_router(pagos.router)
app.include_router(pagos.portal_router)
app.include_router(pagos.webhook_router)
app.include_router(asistencias.router)
app.include_router(reportes.router)
app.include_router(auth.router)
app.include_router(usuarios.router)
app.include_router(respaldos.router)
app.include_router(evaluaciones.router)
app.include_router(sesiones.router)
app.include_router(inscripciones.router)
app.include_router(finanzas.router)
app.include_router(kits.router)
app.include_router(horas_coach.router)
app.include_router(diagnostico_brevo.router)

@app.get("/", include_in_schema=False)
def read_root():
    return RedirectResponse(url="/login")


@app.get("/login", include_in_schema=False)
def pagina_login():
    return FileResponse(STATIC_DIR / "login.html", headers={"Cache-Control": "no-cache"})


@app.get("/inscribirme", include_in_schema=False)
def pagina_inscripcion():
    return FileResponse(STATIC_DIR / "inscribirme.html", headers={"Cache-Control": "no-cache"})


@app.get("/app", include_in_schema=False)
def pagina_aplicacion():
    return FileResponse(STATIC_DIR / "index.html", headers={"Cache-Control": "no-cache"})

@app.get("/health/db")
def check_database_connection(
    db: Session = Depends(get_db),
    _current_user: models.UsuarioModel = Depends(auth.exigir_rol("administrador")),
):
    try:
        result = db.execute(text("SELECT CURRENT_TIMESTAMP;")).fetchone()
        database_name = engine.url.database or ""
        if engine.dialect.name == "sqlite":
            database_name = Path(database_name).name
        return {
            "estado_conexion": "Exitoso",
            "motor": engine.dialect.name,
            "base_datos": database_name,
            "hora_actual_servidor": str(result[0])
        }
    except SQLAlchemyError as error:
        logger.exception("No se pudo consultar la salud de la base de datos.")
        raise HTTPException(status_code=503, detail="No fue posible consultar la base de datos.") from error


@app.get("/static/avatars/{_filename:path}", include_in_schema=False)
def bloquear_avatar_publico(_filename: str):
    raise HTTPException(status_code=404, detail="El recurso no existe.")


@app.get("/service-worker.js", include_in_schema=False)
def service_worker():
    return FileResponse(
        STATIC_DIR / "service-worker.js",
        media_type="application/javascript",
        headers={"Cache-Control": "no-cache", "Service-Worker-Allowed": "/"},
    )

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
