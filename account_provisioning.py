import hashlib
import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from unicodedata import normalize

from sqlalchemy import func
from sqlalchemy.orm import Session

from email_service import enviar_correo
from routers.auth import obtener_password_hash
import models


def normalizar_email(email: str) -> str:
    email = email.strip().lower()
    if "@" not in email or email.startswith("@") or email.endswith("@"):
        raise ValueError("Ingresa un correo electrónico válido.")
    return email


def buscar_usuario_por_email(db: Session, email: str):
    return db.query(models.UsuarioModel).filter(
        func.lower(models.UsuarioModel.email) == normalizar_email(email)
    ).first()


def _username_disponible(db: Session, base: str) -> str:
    candidato = base[:50].strip(".") or "usuario"
    sufijo = 1
    while db.query(models.UsuarioModel.id).filter(
        func.lower(models.UsuarioModel.username) == candidato.lower()
    ).first():
        texto_sufijo = f".{sufijo}"
        candidato = f"{base[:50 - len(texto_sufijo)].rstrip('.')}{texto_sufijo}"
        sufijo += 1
    return candidato


def generar_username(
    nombre: str,
    identificador: str,
    db: Session,
    *,
    primer_nombre: str | None = None,
    primer_apellido: str | None = None,
) -> str:
    def normalizar_partes(valor: str) -> list[str]:
        nombre_normalizado = (
            normalize("NFKD", valor)
            .encode("ascii", "ignore")
            .decode("ascii")
            .lower()
        )
        return re.findall(r"[a-z0-9]+", nombre_normalizado)

    partes = normalizar_partes(nombre)
    if primer_nombre and primer_apellido:
        partes_nombre = normalizar_partes(primer_nombre)
        partes_apellido = normalizar_partes(primer_apellido)
        if partes_nombre and partes_apellido:
            return _username_disponible(
                db,
                f"{partes_nombre[0]}.{partes_apellido[0]}",
            )

    if not partes:
        return _username_disponible(db, "usuario")

    primer_nombre = partes[0]
    primer_apellido = partes[2] if len(partes) >= 4 else partes[-1]
    return _username_disponible(db, f"{primer_nombre}.{primer_apellido}")


def crear_cuenta_con_acceso_temporal(
    db: Session,
    *,
    nombre: str,
    identificador: str,
    email: str,
    rol: str,
    alumno_id: int,
    activo: bool = True,
    pendiente_documento: bool = False,
    primer_nombre_usuario: str | None = None,
    primer_apellido_usuario: str | None = None,
):
    email_normalizado = normalizar_email(email)
    clave_aleatoria_no_enviada = secrets.token_urlsafe(48)
    usuario = models.UsuarioModel(
        username=generar_username(
            nombre,
            identificador,
            db,
            primer_nombre=primer_nombre_usuario,
            primer_apellido=primer_apellido_usuario,
        ),
        email=email_normalizado,
        hashed_password=obtener_password_hash(clave_aleatoria_no_enviada),
        rol=rol,
        activo=activo,
        desactivado_por_ficha_incompleta=pendiente_documento,
    )
    db.add(usuario)
    db.flush()
    db.add(models.UsuarioAlumnoModel(usuario_id=usuario.id, alumno_id=alumno_id))

    if not activo:
        return usuario, None

    clave_temporal = secrets.token_urlsafe(24)
    ahora = datetime.now(timezone.utc)
    db.add(
        models.PasswordResetTokenModel(
            usuario_id=usuario.id,
            token_hash=hashlib.sha256(clave_temporal.encode("utf-8")).hexdigest(),
            creado_en=ahora,
            vence_en=ahora + timedelta(minutes=30),
        )
    )
    return usuario, clave_temporal


def enviar_correo_acceso_temporal(usuario, nombre: str, clave_temporal: str):
    url = _url_publica_aplicacion()
    url_ingreso = f"{url}/login" if url else "/login"
    enviar_correo(
        usuario.email,
        "Activa tu acceso - FVC Volleyball Club Noeud Sportif",
        (
            f"Hola {nombre},\n\n"
            "Tu cuenta de FVC Volleyball Club Noeud Sportif ya está creada.\n\n"
            f"Usuario: {usuario.username}\n"
            f"Clave temporal: {clave_temporal}\n"
            f"Ingreso: {url_ingreso}\n\n"
            "La clave temporal vence en 30 minutos y no permite iniciar sesión. "
            "En la pantalla de ingreso selecciona «Olvidé mi contraseña», usa "
            "esta clave temporal y crea tu contraseña personal para activar el acceso.\n"
            "Si no solicitaste esta cuenta, comunícate con el club."
        ),
    )


def enviar_aviso_acceso_existente(usuario, nombre: str):
    url = _url_publica_aplicacion()
    url_ingreso = f"{url}/login" if url else "/login"
    enviar_correo(
        usuario.email,
        "Deportista vinculado a tu cuenta - FVC Volleyball Club Noeud Sportif",
        (
            f"Hola {nombre},\n\n"
            "Se vinculó un deportista a tu cuenta de acudiente. "
            "Tu usuario y contraseña actuales no cambiaron.\n\n"
            f"Usuario: {usuario.username}\n"
            f"Ingreso: {url_ingreso}\n"
        ),
    )


def _url_publica_aplicacion() -> str:
    return (
        os.getenv("APP_PUBLIC_URL")
        or os.getenv("RENDER_EXTERNAL_URL", "")
    ).strip().rstrip("/")


def invalidar_clave_temporal(db: Session, usuario_id: int, clave_temporal: str):
    token_hash = hashlib.sha256(clave_temporal.encode("utf-8")).hexdigest()
    token = db.query(models.PasswordResetTokenModel).filter(
        models.PasswordResetTokenModel.usuario_id == usuario_id,
        models.PasswordResetTokenModel.token_hash == token_hash,
        models.PasswordResetTokenModel.usado_en.is_(None),
    ).first()
    if token:
        token.usado_en = datetime.now(timezone.utc)
