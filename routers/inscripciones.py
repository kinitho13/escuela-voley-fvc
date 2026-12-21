import os
import logging
from datetime import date, datetime
from typing import Literal, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy.orm import Session

from access_restrictions import documento_tiene_restriccion, normalizar_documento_acceso
from account_provisioning import (
    buscar_usuario_por_email,
    crear_cuenta_con_acceso_temporal,
    enviar_aviso_acceso_existente,
    enviar_correo_acceso_temporal,
    invalidar_clave_temporal,
    normalizar_email,
)
from categorias import categoria_por_edad_sexo, normalizar_sexo
from database import get_db
from email_service import EmailError, validar_configuracion_smtp
import models


router = APIRouter(prefix="/inscripciones", tags=["Inscripciones"])
logger = logging.getLogger(__name__)


class InscripcionCreate(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    documento: str = Field(..., min_length=1, max_length=20)
    nombre_completo: Optional[str] = Field(None, min_length=1, max_length=120)
    nombre: Optional[str] = Field(None, max_length=60)
    apellido: Optional[str] = Field(None, max_length=60)
    email: str = Field(..., min_length=3, max_length=100)
    email_acudiente: str = Field(..., min_length=3, max_length=100)
    fecha_nacimiento: Optional[date] = None
    sexo: Optional[Literal["Masculino", "Femenino"]] = None
    telefono: Optional[str] = Field(None, max_length=20)
    nombre_acudiente: Optional[str] = Field(None, max_length=120)
    telefono_acudiente: Optional[str] = Field(None, max_length=20)

    @model_validator(mode="before")
    @classmethod
    def compatibilidad_campos(cls, values):
        if not isinstance(values, dict):
            return values
        valores = dict(values)
        valores.setdefault("nombre_completo", valores.pop("name", None))
        if valores.get("apellido") and valores.get("nombre_completo"):
            valores["nombre_completo"] = f"{valores['nombre_completo']} {valores['apellido']}".strip()
        elif valores.get("apellido") and valores.get("nombre"):
            valores["nombre_completo"] = f"{valores['nombre']} {valores['apellido']}".strip()
        elif valores.get("nombre") and not valores.get("nombre_completo"):
            valores["nombre_completo"] = valores["nombre"]
        valores.setdefault("email", valores.pop("correo", None))
        valores.setdefault(
            "email_acudiente",
            valores.pop("correo_acudiente", valores.pop("email_del_acudiente", None)),
        )
        valores.setdefault("telefono", valores.pop("telefono_contacto", None))
        valores.setdefault("fecha_nacimiento", valores.pop("fecha_nacimiento", None))
        valores.setdefault("sexo", valores.pop("sex", None))
        valores.setdefault("documento", valores.pop("numero_de_documento", None))
        fecha = valores.get("fecha_nacimiento")
        if isinstance(fecha, str) and fecha.strip():
            texto = fecha.strip()
            for formato in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y"):
                try:
                    valores["fecha_nacimiento"] = datetime.strptime(texto, formato).date()
                    break
                except ValueError:
                    continue
        if not str(valores.get("nombre_completo") or "").strip():
            raise ValueError("El nombre completo es obligatorio.")
        if not str(valores.get("documento") or "").strip():
            raise ValueError("El documento es obligatorio.")
        return valores

    @field_validator("documento", "nombre_completo", "email", "telefono", mode="before")
    @classmethod
    def normalizar_textos(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator("documento")
    @classmethod
    def validar_documento(cls, value):
        normalizar_documento_acceso(value)
        return value

    @field_validator("email", "email_acudiente")
    @classmethod
    def validar_email(cls, value):
        return normalizar_email(value)

    @field_validator("sexo", mode="before")
    @classmethod
    def normalizar_sexo(cls, value):
        return normalizar_sexo(value)

    @model_validator(mode="after")
    def correos_de_cuentas_distintos(self):
        if self.email == self.email_acudiente:
            raise ValueError("El deportista y el acudiente deben usar correos diferentes.")
        return self


class InscripcionResponse(BaseModel):
    mensaje: str
    usuario: str
    usuario_acudiente: str
    alumno_id: int
    correo_enviado: bool
    correo_acudiente_enviado: bool
    errores_correo: list[str] = Field(default_factory=list)


@router.post("/publica", response_model=InscripcionResponse, status_code=status.HTTP_201_CREATED)
def registrar_inscripcion_publica(
    datos: InscripcionCreate,
    db: Session = Depends(get_db),
):
    return _registrar_inscripcion(datos, db)


@router.post("/webhook", response_model=InscripcionResponse, status_code=status.HTTP_201_CREATED)
def registrar_inscripcion_webhook(
    datos: InscripcionCreate,
    db: Session = Depends(get_db),
    inscripcion_token: Optional[str] = Header(None, alias="X-Inscripcion-Token"),
):
    secreto = os.getenv("INSCRIPCION_WEBHOOK_SECRET", "").strip()
    if not secreto or inscripcion_token != secreto:
        raise HTTPException(status_code=401, detail="Token de inscripción inválido.")
    return _registrar_inscripcion(datos, db)


def _registrar_inscripcion(datos: InscripcionCreate, db: Session):
    try:
        validar_configuracion_smtp()
    except EmailError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error

    documento = datos.documento.strip()
    email = normalizar_email(datos.email)
    email_acudiente = normalizar_email(datos.email_acudiente)
    nombre = datos.nombre_completo.strip()

    if documento_tiene_restriccion(db, documento):
        raise HTTPException(
            status_code=403,
            detail="No se puede completar la inscripción con este documento. Comunícate con el club.",
        )

    if buscar_usuario_por_email(db, email):
        raise HTTPException(
            status_code=409,
            detail="Ya existe una cuenta con el correo del deportista.",
        )

    if db.query(models.AlumnoModel.id).filter(models.AlumnoModel.documento == documento).first():
        raise HTTPException(status_code=409, detail="Ya existe un deportista con ese documento.")

    acudiente_existente = buscar_usuario_por_email(db, email_acudiente)
    if acudiente_existente and (
        acudiente_existente.rol != "acudiente" or not acudiente_existente.activo
    ):
        raise HTTPException(
            status_code=409,
            detail="El correo del acudiente ya pertenece a otra cuenta o está inactiva.",
        )

    sexo = normalizar_sexo(datos.sexo)
    categoria = categoria_por_edad_sexo(datos.fecha_nacimiento, sexo) or "Sin categoría"
    alumno = models.AlumnoModel(
        documento=documento,
        nombre_completo=nombre,
        fecha_nacimiento=datos.fecha_nacimiento,
        sexo=sexo,
        categoria=categoria,
        telefono=datos.telefono,
        nombre_acudiente=datos.nombre_acudiente,
        telefono_acudiente=datos.telefono_acudiente,
    )
    db.add(alumno)
    db.flush()

    usuario, clave_temporal = crear_cuenta_con_acceso_temporal(
        db,
        nombre=nombre,
        identificador=documento,
        email=email,
        rol="alumno",
        alumno_id=alumno.id,
    )
    if acudiente_existente:
        db.add(
            models.UsuarioAlumnoModel(
                usuario_id=acudiente_existente.id,
                alumno_id=alumno.id,
            )
        )
        acudiente = acudiente_existente
        clave_acudiente = None
    else:
        acudiente, clave_acudiente = crear_cuenta_con_acceso_temporal(
            db,
            nombre=datos.nombre_acudiente or f"Acudiente de {nombre}",
            identificador=email_acudiente.split("@", 1)[0],
            email=email_acudiente,
            rol="acudiente",
            alumno_id=alumno.id,
        )

    db.commit()
    db.refresh(usuario)
    db.refresh(acudiente)
    db.refresh(alumno)

    errores_correo = []
    correo_deportista_enviado = False
    correo_acudiente_enviado = False
    try:
        enviar_correo_acceso_temporal(usuario, nombre, clave_temporal)
        correo_deportista_enviado = True
    except EmailError as error:
        invalidar_clave_temporal(db, usuario.id, clave_temporal)
        logger.exception("No se pudo enviar acceso del deportista usuario_id=%s", usuario.id)
        errores_correo.append(f"Deportista: {error}")
    try:
        if clave_acudiente:
            enviar_correo_acceso_temporal(
                acudiente,
                datos.nombre_acudiente or f"Acudiente de {nombre}",
                clave_acudiente,
            )
        else:
            enviar_aviso_acceso_existente(
                acudiente,
                datos.nombre_acudiente or f"Acudiente de {nombre}",
            )
        correo_acudiente_enviado = True
    except EmailError as error:
        if clave_acudiente:
            invalidar_clave_temporal(db, acudiente.id, clave_acudiente)
        logger.exception("No se pudo enviar aviso del acudiente usuario_id=%s", acudiente.id)
        errores_correo.append(f"Acudiente: {error}")
    if errores_correo:
        db.commit()
        mensaje = (
            "La inscripción y las cuentas quedaron creadas, pero no se pudo enviar "
            "uno o más correos. Revisa los errores y solicita nuevamente el acceso."
        )
    else:
        mensaje = "Inscripción registrada y accesos enviados al deportista y al acudiente."

    return InscripcionResponse(
        mensaje=mensaje,
        usuario=usuario.username,
        usuario_acudiente=acudiente.username,
        alumno_id=alumno.id,
        correo_enviado=correo_deportista_enviado,
        correo_acudiente_enviado=correo_acudiente_enviado,
        errores_correo=errores_correo,
    )
