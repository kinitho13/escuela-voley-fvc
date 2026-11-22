from pathlib import Path

from fastapi.staticfiles import StaticFiles
from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from sqlalchemy.orm import Session
from sqlalchemy import inspect, text

from database import engine, Base, get_db, SessionLocal
from routers import alumnos, planes, suscripciones, pagos, asistencias, reportes, auth, usuarios, respaldos
import models

STATIC_DIR = Path(__file__).resolve().parent / "static"

# 1. Crear tablas automáticamente si no existen
Base.metadata.create_all(bind=engine)


def garantizar_administrador_activo():
    with SessionLocal() as db:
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

# 2. Instanciar la aplicación FastAPI
app = FastAPI(
    title="Sistema de Gestión - Escuela de Vóley",
    description="API backend modular para control de asistencias, pagos y suscripciones",
    version="2.0.0"
)

# 3. Configuración de CORS (Permitir conexiones desde Web/Móvil)
origenes_permitidos = [
    "http://localhost",
    "http://localhost:3000",  # Habitual para React / Next.js
    "http://localhost:5173",  # Habitual para Vite / Vue
    "http://127.0.0.1:8000",
    "*" # En desarrollo total; en producción especifica tus dominios exactos
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origenes_permitidos,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 4. Registrar los módulos (routers)
app.include_router(alumnos.router)
app.include_router(planes.router)
app.include_router(suscripciones.router)
app.include_router(pagos.router)
app.include_router(asistencias.router)
app.include_router(reportes.router)
app.include_router(auth.router)
app.include_router(usuarios.router)
app.include_router(respaldos.router)

@app.get("/", include_in_schema=False)
def read_root():
    return RedirectResponse(url="/login")


@app.get("/login", include_in_schema=False)
def pagina_login():
    return FileResponse(STATIC_DIR / "login.html")


@app.get("/app", include_in_schema=False)
def pagina_aplicacion():
    return FileResponse(STATIC_DIR / "index.html")

@app.get("/health/db")
def check_database_connection(db: Session = Depends(get_db)):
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
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error de base de datos: {str(e)}")

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
