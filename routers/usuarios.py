from datetime import date
from pathlib import Path
from typing import Literal, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func
from sqlalchemy.orm import Session

from access_restrictions import (
    alumnos_restringidos,
    documento_tiene_restriccion,
    normalizar_documento_acceso,
)
from database import get_db
from routers.auth import (
    MAX_PASSWORD_BYTES,
    emitir_clave_temporal_restauracion,
    exigir_rol,
    get_current_user,
    obtener_password_hash,
)
from categorias import categoria_por_edad_sexo, normalizar_sexo
from email_service import EmailError
import models

router = APIRouter(
    prefix="/usuarios",
    tags=["Usuarios"],
    dependencies=[Depends(exigir_rol("administrador"))],
)
MAX_DOCUMENTO_COACH_SIZE = 5 * 1024 * 1024
DOCUMENTOS_ENTRENADOR = {
    "foto": "Foto del coach",
    "certificacion_laboral": "Certificación laboral",
    "tarjeta_entrenador": "Tarjeta de entrenador",
    "documento_identidad": "Copia del documento",
}


class UsuarioBase(BaseModel):
    username: str = Field(..., min_length=1, max_length=50)
    email: str = Field(..., min_length=3, max_length=100)
    rol: Literal["administrador", "colaborador", "entrenador", "alumno", "acudiente"] = "colaborador"
    valor_hora: float = Field(default=0, ge=0, le=100000000)

    @field_validator("username", "email")
    @classmethod
    def quitar_espacios(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("Este campo no puede estar vacío.")
        return value


class DeportistaCreate(BaseModel):
    documento: str = Field(..., min_length=1, max_length=20)
    nombre_completo: str = Field(..., min_length=1, max_length=120)
    fecha_nacimiento: Optional[date] = None
    sexo: Optional[Literal["Masculino", "Femenino"]] = None
    categoria: Optional[str] = Field(None, max_length=50)
    telefono: Optional[str] = Field(None, max_length=20)
    nombre_acudiente: Optional[str] = Field(None, max_length=120)
    telefono_acudiente: Optional[str] = Field(None, max_length=20)

    @field_validator("documento", "nombre_completo", "categoria", mode="before")
    @classmethod
    def normalizar_obligatorios(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator("documento")
    @classmethod
    def validar_documento(cls, value):
        normalizar_documento_acceso(value)
        return value

    @field_validator("documento", "nombre_completo", "categoria")
    @classmethod
    def validar_obligatorios(cls, value):
        if not value:
            raise ValueError("Este campo es obligatorio.")
        return value

    @field_validator("telefono", "nombre_acudiente", "telefono_acudiente")
    @classmethod
    def normalizar_opcionales(cls, value):
        return value.strip() or None if isinstance(value, str) else value


class UsuarioCreate(UsuarioBase):
    password: str = Field(..., min_length=8, max_length=MAX_PASSWORD_BYTES)
    alumno_ids: list[int] = Field(default_factory=list)
    nuevo_deportista: Optional[DeportistaCreate] = None

    @field_validator("password")
    @classmethod
    def password_cabe_en_bcrypt(cls, value):
        if len(value.encode("utf-8")) > MAX_PASSWORD_BYTES:
            raise ValueError("La contraseña no puede superar 1024 bytes.")
        return value


class UsuarioUpdate(UsuarioBase):
    activo: bool
    password: Optional[str] = Field(None, min_length=8, max_length=MAX_PASSWORD_BYTES)
    alumno_ids: Optional[list[int]] = None

    @field_validator("password")
    @classmethod
    def password_cabe_en_bcrypt(cls, value):
        if value is not None and len(value.encode("utf-8")) > MAX_PASSWORD_BYTES:
            raise ValueError("La contraseña no puede superar 1024 bytes.")
        return value


class UsuarioResponse(UsuarioBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    activo: bool
    desactivado_por_ficha_incompleta: bool = False
    alumno_ids: list[int] = Field(default_factory=list)
    documentos_entrenador: list[str] = Field(default_factory=list)


def _verificar_usuario_unico(db: Session, username: str, email: str, usuario_id: Optional[int] = None):
    consulta = db.query(models.UsuarioModel).filter(
        (func.lower(models.UsuarioModel.username) == username.lower())
        | (models.UsuarioModel.email == email)
    )
    if usuario_id is not None:
        consulta = consulta.filter(models.UsuarioModel.id != usuario_id)
    existente = consulta.first()
    if existente:
        if existente.username.lower() == username.lower():
            raise HTTPException(status_code=409, detail="El nombre de usuario ya está en uso.")
        raise HTTPException(status_code=409, detail="El correo electrónico ya está en uso.")


def _validar_alumnos_vinculados(
    db: Session,
    rol: str,
    alumno_ids: list[int],
    usuario_id: Optional[int] = None,
    permitir_inactivos: bool = False,
) -> list[int]:
    if len(set(alumno_ids)) != len(alumno_ids):
        raise HTTPException(status_code=422, detail="No repitas deportistas en los accesos vinculados.")
    restringidos = alumnos_restringidos(db, alumno_ids)
    if restringidos:
        raise HTTPException(
            status_code=403,
            detail="No se puede crear ni vincular acceso para un deportista con restricción.",
        )
    if rol == "alumno" and len(alumno_ids) != 1:
        raise HTTPException(status_code=422, detail="La cuenta de deportista debe vincularse a una sola ficha.")
    if rol == "acudiente" and not alumno_ids:
        raise HTTPException(status_code=422, detail="La cuenta de acudiente debe vincularse al menos a un deportista.")
    if rol not in {"alumno", "acudiente"} and alumno_ids:
        raise HTTPException(status_code=422, detail="Solo las cuentas de deportista o acudiente se vinculan a fichas.")

    consulta_alumnos = db.query(models.AlumnoModel.id)
    if alumno_ids:
        consulta_alumnos = consulta_alumnos.filter(models.AlumnoModel.id.in_(alumno_ids))
        if not permitir_inactivos:
            consulta_alumnos = consulta_alumnos.filter(models.AlumnoModel.activo.is_(True))
        existentes = {alumno_id for (alumno_id,) in consulta_alumnos.all()}
    else:
        existentes = set()
    if existentes != set(alumno_ids):
        raise HTTPException(
            status_code=404,
            detail="Uno o más deportistas vinculados no existen"
            + ("" if permitir_inactivos else " o están inactivos")
            + ".",
        )

    if rol == "alumno":
        propietario = (
            db.query(models.UsuarioAlumnoModel.id)
            .join(models.UsuarioModel, models.UsuarioModel.id == models.UsuarioAlumnoModel.usuario_id)
            .filter(
                models.UsuarioAlumnoModel.alumno_id == alumno_ids[0],
                models.UsuarioModel.rol == "alumno",
                models.UsuarioModel.id != (usuario_id or 0),
            )
            .first()
        )
        if propietario:
            raise HTTPException(status_code=409, detail="Este deportista ya tiene una cuenta vinculada.")
    return alumno_ids


def _ids_alumno(db: Session, usuario_id: int) -> list[int]:
    return [
        alumno_id
        for (alumno_id,) in db.query(models.UsuarioAlumnoModel.alumno_id)
        .filter(models.UsuarioAlumnoModel.usuario_id == usuario_id)
        .order_by(models.UsuarioAlumnoModel.alumno_id)
        .all()
    ]


def _hay_deportistas_sin_documento(db: Session, alumno_ids: list[int]) -> bool:
    if not alumno_ids:
        return False
    return db.query(models.AlumnoModel.id).filter(
        models.AlumnoModel.id.in_(alumno_ids),
        models.AlumnoModel.documento.is_(None),
    ).first() is not None


def _respuesta_usuario(db: Session, usuario: models.UsuarioModel) -> dict:
    respuesta = UsuarioResponse.model_validate(usuario).model_dump()
    respuesta["alumno_ids"] = _ids_alumno(db, usuario.id)
    respuesta["documentos_entrenador"] = [
        tipo
        for (tipo,) in db.query(models.DocumentoEntrenadorModel.tipo).filter(
            models.DocumentoEntrenadorModel.usuario_id == usuario.id
        ).all()
    ]
    return respuesta


def _validar_documento_entrenador(contenido: bytes, content_type: str, tipo: str) -> Optional[str]:
    if tipo == "foto":
        if content_type == "image/jpeg" and contenido.startswith(b"\xff\xd8\xff"):
            return content_type
        if content_type == "image/png" and contenido.startswith(b"\x89PNG\r\n\x1a\n"):
            return content_type
        return None
    if content_type == "application/pdf" and contenido.startswith(b"%PDF-"):
        return content_type
    if content_type == "image/jpeg" and contenido.startswith(b"\xff\xd8\xff"):
        return content_type
    if content_type == "image/png" and contenido.startswith(b"\x89PNG\r\n\x1a\n"):
        return content_type
    return None


@router.post("/{usuario_id}/documentos-entrenador")
async def cargar_documentos_entrenador(
    usuario_id: int,
    foto: Optional[UploadFile] = File(None),
    certificacion_laboral: Optional[UploadFile] = File(None),
    tarjeta_entrenador: Optional[UploadFile] = File(None),
    documento_identidad: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db),
):
    usuario = db.get(models.UsuarioModel, usuario_id)
    if not usuario or usuario.rol != "entrenador":
        raise HTTPException(status_code=404, detail="No se encontró la cuenta de coach.")
    archivos = {
        "foto": foto,
        "certificacion_laboral": certificacion_laboral,
        "tarjeta_entrenador": tarjeta_entrenador,
        "documento_identidad": documento_identidad,
    }
    cargados = 0
    for tipo, archivo in archivos.items():
        if archivo is None or not archivo.filename:
            continue
        contenido = await archivo.read(MAX_DOCUMENTO_COACH_SIZE + 1)
        await archivo.close()
        if len(contenido) > MAX_DOCUMENTO_COACH_SIZE:
            raise HTTPException(status_code=413, detail=f"El archivo «{DOCUMENTOS_ENTRENADOR[tipo]}» supera 5 MB.")
        tipo_archivo = _validar_documento_entrenador(
            contenido,
            archivo.content_type or "",
            tipo,
        )
        if not tipo_archivo:
            formatos = "JPG o PNG" if tipo == "foto" else "PDF, JPG o PNG"
            raise HTTPException(
                status_code=415,
                detail=f"«{DOCUMENTOS_ENTRENADOR[tipo]}» debe ser un archivo {formatos} válido.",
            )
        documento = db.query(models.DocumentoEntrenadorModel).filter(
            models.DocumentoEntrenadorModel.usuario_id == usuario_id,
            models.DocumentoEntrenadorModel.tipo == tipo,
        ).first()
        if documento is None:
            documento = models.DocumentoEntrenadorModel(usuario_id=usuario_id, tipo=tipo)
            db.add(documento)
        documento.nombre_archivo = Path(archivo.filename).name[:120]
        documento.tipo_archivo = tipo_archivo
        documento.contenido = contenido
        cargados += 1
    if not cargados:
        raise HTTPException(status_code=422, detail="Adjunta al menos un documento del coach.")
    db.commit()
    return {
        "usuario_id": usuario_id,
        "documentos_entrenador": _respuesta_usuario(db, usuario)["documentos_entrenador"],
        "mensaje": "Documentos del coach guardados.",
    }


@router.get("/{usuario_id}/documentos-entrenador/{tipo}")
def descargar_documento_entrenador(
    usuario_id: int,
    tipo: str,
    db: Session = Depends(get_db),
):
    if tipo not in DOCUMENTOS_ENTRENADOR:
        raise HTTPException(status_code=404, detail="El tipo de documento no existe.")
    documento = db.query(models.DocumentoEntrenadorModel).filter(
        models.DocumentoEntrenadorModel.usuario_id == usuario_id,
        models.DocumentoEntrenadorModel.tipo == tipo,
    ).first()
    if not documento:
        raise HTTPException(status_code=404, detail="El documento del coach no está cargado.")
    return Response(
        content=documento.contenido,
        media_type=documento.tipo_archivo,
        headers={
            "Content-Disposition": f'inline; filename="{documento.nombre_archivo}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


def _evitar_perder_ultimo_admin(db: Session, usuario: models.UsuarioModel):
    if usuario.rol != "administrador" or not usuario.activo:
        return
    otros_admins = db.query(models.UsuarioModel.id).filter(
        models.UsuarioModel.rol == "administrador",
        models.UsuarioModel.activo.is_(True),
        models.UsuarioModel.id != usuario.id,
    ).first()
    if not otros_admins:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No se puede desactivar o eliminar al último administrador activo.",
        )


@router.get("/", response_model=list[UsuarioResponse])
def listar_usuarios(db: Session = Depends(get_db)):
    usuarios = db.query(models.UsuarioModel).order_by(models.UsuarioModel.username).all()
    return [_respuesta_usuario(db, usuario) for usuario in usuarios]


@router.post("/", response_model=UsuarioResponse, status_code=status.HTTP_201_CREATED)
def crear_usuario(
    datos: UsuarioCreate,
    db: Session = Depends(get_db),
):
    _verificar_usuario_unico(db, datos.username, datos.email)
    alumno_ids = list(datos.alumno_ids)
    if datos.nuevo_deportista:
        if datos.rol != "acudiente":
            raise HTTPException(
                status_code=422,
                detail="Solo al crear una cuenta de acudiente se puede registrar un deportista nuevo.",
            )
        if alumno_ids:
            _validar_alumnos_vinculados(db, "acudiente", alumno_ids)
        deportista_existente = db.query(models.AlumnoModel.id).filter(
            models.AlumnoModel.documento == datos.nuevo_deportista.documento
        ).first()
        if deportista_existente:
            raise HTTPException(
                status_code=409,
                detail="Ya existe un deportista con ese documento. Selecciónalo en la lista.",
            )
        if documento_tiene_restriccion(db, datos.nuevo_deportista.documento):
            raise HTTPException(
                status_code=403,
                detail="No se puede crear ni vincular acceso para un deportista con restricción.",
            )
        deportista_data = datos.nuevo_deportista.model_dump()
        sexo = normalizar_sexo(deportista_data.get("sexo"))
        categoria = categoria_por_edad_sexo(deportista_data.get("fecha_nacimiento"), sexo)
        deportista_data["sexo"] = sexo
        deportista_data["categoria"] = categoria or deportista_data.get("categoria") or "Sin categoría"
        deportista = models.AlumnoModel(**deportista_data)
        db.add(deportista)
        db.flush()
        alumno_ids.append(deportista.id)
    alumno_ids = _validar_alumnos_vinculados(db, datos.rol, alumno_ids)
    ficha_incompleta = (
        datos.rol in {"alumno", "acudiente"}
        and _hay_deportistas_sin_documento(db, alumno_ids)
    )
    usuario = models.UsuarioModel(
        username=datos.username,
        email=datos.email,
        hashed_password=obtener_password_hash(datos.password),
        rol=datos.rol,
        activo=not ficha_incompleta,
        desactivado_por_ficha_incompleta=ficha_incompleta,
        valor_hora=datos.valor_hora if datos.rol == "entrenador" else 0,
    )
    db.add(usuario)
    db.flush()
    db.add_all(
        models.UsuarioAlumnoModel(usuario_id=usuario.id, alumno_id=alumno_id)
        for alumno_id in alumno_ids
    )
    db.commit()
    db.refresh(usuario)
    return _respuesta_usuario(db, usuario)


@router.put("/{usuario_id}", response_model=UsuarioResponse)
def actualizar_usuario(
    usuario_id: int,
    datos: UsuarioUpdate,
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    usuario = db.query(models.UsuarioModel).filter(models.UsuarioModel.id == usuario_id).first()
    if not usuario:
        raise HTTPException(status_code=404, detail="El usuario no existe.")

    if usuario.id == current_user.id and (datos.rol != "administrador" or not datos.activo):
        raise HTTPException(status_code=409, detail="No puedes cambiar tu propia cuenta a colaborador o desactivarla.")
    _verificar_usuario_unico(db, datos.username, datos.email, usuario_id)
    alumno_ids_actuales = _ids_alumno(db, usuario.id)
    alumno_ids = datos.alumno_ids
    if alumno_ids is None:
        alumno_ids = alumno_ids_actuales if datos.rol in {"alumno", "acudiente"} else []
    permitir_inactivos = (
        datos.rol == usuario.rol
        and (datos.alumno_ids is None or datos.alumno_ids == alumno_ids_actuales)
    )
    alumno_ids = _validar_alumnos_vinculados(
        db,
        datos.rol,
        alumno_ids,
        usuario.id,
        permitir_inactivos=permitir_inactivos,
    )
    if datos.activo and datos.rol in {"alumno", "acudiente"} and (
        _hay_deportistas_sin_documento(db, alumno_ids)
    ):
        raise HTTPException(
            status_code=409,
            detail="Completa el documento de los deportistas vinculados antes de activar este acceso.",
        )
    nuevo_rol = datos.rol
    nuevo_estado = datos.activo
    if usuario.rol == "administrador" and usuario.activo and (
        nuevo_rol != "administrador" or not nuevo_estado
    ):
        _evitar_perder_ultimo_admin(db, usuario)

    usuario.username = datos.username
    usuario.email = datos.email
    cambio_estado_o_rol = usuario.activo != nuevo_estado or usuario.rol != nuevo_rol
    usuario.rol = nuevo_rol
    usuario.activo = nuevo_estado
    usuario.valor_hora = datos.valor_hora if nuevo_rol == "entrenador" else 0
    if cambio_estado_o_rol:
        usuario.desactivado_por_mora = False
        usuario.desactivado_por_ficha_incompleta = False
        usuario.token_version += 1
    if datos.password:
        usuario.hashed_password = obtener_password_hash(datos.password)
        usuario.token_version += 1
    db.query(models.UsuarioAlumnoModel).filter(
        models.UsuarioAlumnoModel.usuario_id == usuario.id
    ).delete(synchronize_session=False)
    db.add_all(
        models.UsuarioAlumnoModel(usuario_id=usuario.id, alumno_id=alumno_id)
        for alumno_id in alumno_ids
    )
    db.commit()
    db.refresh(usuario)
    return _respuesta_usuario(db, usuario)


@router.post("/{usuario_id}/restablecer-contrasena", status_code=status.HTTP_202_ACCEPTED)
def restablecer_contrasena_usuario(
    usuario_id: int,
    db: Session = Depends(get_db),
):
    usuario = db.query(models.UsuarioModel).filter(
        models.UsuarioModel.id == usuario_id
    ).first()
    if not usuario:
        raise HTTPException(status_code=404, detail="El usuario no existe.")
    if not usuario.activo:
        raise HTTPException(
            status_code=409,
            detail="Activa la cuenta antes de enviar una contraseña temporal.",
        )
    try:
        enviada = emitir_clave_temporal_restauracion(db, usuario)
    except EmailError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    if not enviada:
        raise HTTPException(
            status_code=429,
            detail="Ya se envió una contraseña temporal recientemente. Espera un minuto para volver a solicitarla.",
        )
    return {"mensaje": "Se envió una contraseña temporal al correo registrado."}


@router.delete("/{usuario_id}", status_code=status.HTTP_204_NO_CONTENT)
def eliminar_usuario(
    usuario_id: int,
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    usuario = db.query(models.UsuarioModel).filter(models.UsuarioModel.id == usuario_id).first()
    if not usuario:
        raise HTTPException(status_code=404, detail="El usuario no existe.")
    if usuario.id == current_user.id:
        raise HTTPException(status_code=409, detail="No puedes eliminar tu propia cuenta.")
    _evitar_perder_ultimo_admin(db, usuario)
    db.query(models.UsuarioAlumnoModel).filter(
        models.UsuarioAlumnoModel.usuario_id == usuario.id
    ).delete(synchronize_session=False)
    db.query(models.DocumentoEntrenadorModel).filter(
        models.DocumentoEntrenadorModel.usuario_id == usuario.id
    ).delete(synchronize_session=False)
    db.delete(usuario)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
