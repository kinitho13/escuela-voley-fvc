import re
from datetime import datetime, timezone
from unicodedata import normalize

from sqlalchemy.orm import Session

import models


def normalizar_documento_acceso(documento: str) -> str:
    texto = normalize("NFKD", documento.strip()).encode("ascii", "ignore").decode("ascii")
    normalizado = re.sub(r"[^A-Za-z0-9]", "", texto).upper()
    if not normalizado:
        raise ValueError("Ingresa un número de documento válido.")
    if len(normalizado) > 20:
        raise ValueError("El documento no puede superar 20 caracteres.")
    return normalizado


def documentos_restringidos(db: Session) -> set[str]:
    return {
        restriccion.documento
        for restriccion in db.query(models.RestriccionAccesoDeportistaModel).all()
    }


def documento_tiene_restriccion(db: Session, documento: str) -> bool:
    return normalizar_documento_acceso(documento) in documentos_restringidos(db)


def _documento_coincide(documento: str, documento_normalizado: str) -> bool:
    if not isinstance(documento, str) or not documento.strip():
        return False
    try:
        return normalizar_documento_acceso(documento) == documento_normalizado
    except ValueError:
        return False


def documento_en_restricciones(documento: str, restricciones: set[str]) -> bool:
    if not isinstance(documento, str) or not documento.strip():
        return False
    try:
        return normalizar_documento_acceso(documento) in restricciones
    except ValueError:
        return False


def alumnos_restringidos(db: Session, alumno_ids: list[int]) -> list[int]:
    if not alumno_ids:
        return []
    documentos = documentos_restringidos(db)
    return [
        alumno_id
        for alumno_id, documento in db.query(
            models.AlumnoModel.id,
            models.AlumnoModel.documento,
        ).filter(models.AlumnoModel.id.in_(alumno_ids)).all()
        if documento_en_restricciones(documento, documentos)
    ]


def aplicar_restriccion(db: Session, documento: str, creado_por: int):
    documento_normalizado = normalizar_documento_acceso(documento)
    existente = db.query(models.RestriccionAccesoDeportistaModel).filter_by(
        documento=documento_normalizado,
    ).first()
    if existente:
        return existente, False

    restriccion = models.RestriccionAccesoDeportistaModel(
        documento=documento_normalizado,
        creado_por=creado_por,
    )
    db.add(restriccion)
    db.flush()

    alumno_ids = [
        alumno_id
        for alumno_id, identificador in db.query(
            models.AlumnoModel.id,
            models.AlumnoModel.documento,
        ).all()
        if _documento_coincide(identificador, documento_normalizado)
    ]
    if alumno_ids:
        usuarios_deportistas = db.query(models.UsuarioModel).join(
            models.UsuarioAlumnoModel,
            models.UsuarioAlumnoModel.usuario_id == models.UsuarioModel.id,
        ).filter(
            models.UsuarioModel.rol == "alumno",
            models.UsuarioAlumnoModel.alumno_id.in_(alumno_ids),
        ).all()
        ahora = datetime.now(timezone.utc)
        for usuario in usuarios_deportistas:
            usuario.activo = False
            usuario.token_version += 1
            db.query(models.PasswordResetTokenModel).filter(
                models.PasswordResetTokenModel.usuario_id == usuario.id,
                models.PasswordResetTokenModel.usado_en.is_(None),
            ).update({"usado_en": ahora}, synchronize_session=False)

        db.query(models.UsuarioAlumnoModel).filter(
            models.UsuarioAlumnoModel.alumno_id.in_(alumno_ids),
        ).delete(synchronize_session=False)

    return restriccion, True
