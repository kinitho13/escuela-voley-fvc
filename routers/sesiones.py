from datetime import date, datetime, time, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy.orm import Session

from database import get_db
from routers.auth import alumnos_vinculados, exigir_roles, get_current_user
import models

router = APIRouter(prefix="/sesiones", tags=["Sesiones de clase"])


class SesionClaseBase(BaseModel):
    categoria: str = Field(..., min_length=1, max_length=50)
    fecha_hora: datetime
    duracion_minutos: int = Field(default=60, ge=15, le=600)
    descripcion: Optional[str] = Field(None, max_length=255)
    coach_id: Optional[int] = None

    @field_validator("categoria")
    @classmethod
    def categoria_no_vacia(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("Selecciona una categoría.")
        return value

    @field_validator("descripcion")
    @classmethod
    def normalizar_descripcion(cls, value):
        return value.strip() or None if value is not None else None


class SesionClaseResponse(SesionClaseBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    coach: Optional[str] = None


class SesionesMasivasCreate(BaseModel):
    categorias: list[str] = Field(default_factory=list, max_length=20)
    categoria: Optional[str] = Field(None, max_length=50)
    fecha_inicio: date
    fecha_fin: date
    hora: time
    duracion_minutos: int = Field(default=60, ge=15, le=600)
    dias_semana: list[int] = Field(..., min_length=1)
    descripcion: Optional[str] = Field(None, max_length=255)
    coach_id: Optional[int] = None

    @model_validator(mode="after")
    def validar_categorias(self):
        categorias = self.categorias or ([self.categoria] if self.categoria is not None else [])
        categorias = [categoria.strip() for categoria in categorias]
        if not categorias or any(not categoria for categoria in categorias):
            raise ValueError("Selecciona al menos una categoría.")
        if any(len(categoria) > 50 for categoria in categorias):
            raise ValueError("Cada categoría debe tener máximo 50 caracteres.")
        self.categorias = list(dict.fromkeys(categorias))
        return self

    @field_validator("dias_semana")
    @classmethod
    def validar_dias(cls, value):
        if any(dia not in range(7) for dia in value):
            raise ValueError("Los días deben estar entre lunes y domingo.")
        return sorted(set(value))

    @field_validator("descripcion")
    @classmethod
    def normalizar_descripcion(cls, value):
        return value.strip() or None if value is not None else None


def _validar_coach_sesion(db: Session, coach_id: Optional[int]) -> Optional[models.UsuarioModel]:
    if coach_id is None:
        return None
    coach = db.get(models.UsuarioModel, coach_id)
    if not coach or coach.rol != "entrenador" or not coach.activo:
        raise HTTPException(status_code=422, detail="Selecciona un coach activo.")
    return coach


def _coach_sesion_para_usuario(
    current_user: models.UsuarioModel,
    coach_id: Optional[int],
) -> Optional[int]:
    if current_user.rol == "entrenador":
        if coach_id is not None and coach_id != current_user.id:
            raise HTTPException(
                status_code=403,
                detail="Solo puedes asignarte sesiones a ti mismo.",
            )
        return current_user.id
    return coach_id


def _respuesta_sesion(db: Session, sesion: models.SesionClaseModel) -> dict:
    coach = db.get(models.UsuarioModel, sesion.coach_id) if sesion.coach_id else None
    return {
        "id": sesion.id,
        "categoria": sesion.categoria,
        "fecha_hora": sesion.fecha_hora,
        "duracion_minutos": sesion.duracion_minutos,
        "descripcion": sesion.descripcion,
        "coach_id": sesion.coach_id,
        "coach": coach.username if coach else None,
    }


@router.get("/", response_model=list[SesionClaseResponse])
def listar_sesiones(
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    consulta = db.query(models.SesionClaseModel)
    if current_user.rol in {"alumno", "acudiente"}:
        deportistas_ids = alumnos_vinculados(db, current_user) or []
        if not deportistas_ids:
            return []
        categorias = {
            categoria
            for (categoria,) in db.query(models.AlumnoModel.categoria)
            .filter(models.AlumnoModel.id.in_(deportistas_ids))
            .distinct()
            .all()
            if categoria
        }
        if not categorias:
            return []
        consulta = consulta.filter(models.SesionClaseModel.categoria.in_(categorias))
    elif current_user.rol not in {"administrador", "entrenador", "colaborador"}:
        raise HTTPException(status_code=403, detail="No tienes permiso para consultar las sesiones.")
    sesiones = consulta.order_by(models.SesionClaseModel.fecha_hora).all()
    return [_respuesta_sesion(db, sesion) for sesion in sesiones]


@router.post(
    "/",
    response_model=SesionClaseResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(exigir_roles("administrador", "entrenador"))],
)
def crear_sesion(
    datos: SesionClaseBase,
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    valores = datos.model_dump()
    valores["coach_id"] = _coach_sesion_para_usuario(current_user, datos.coach_id)
    _validar_coach_sesion(db, valores["coach_id"])
    sesion = models.SesionClaseModel(**valores)
    db.add(sesion)
    db.commit()
    db.refresh(sesion)
    return _respuesta_sesion(db, sesion)


@router.post(
    "/masivas",
    response_model=list[SesionClaseResponse],
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(exigir_roles("administrador", "entrenador"))],
)
def crear_sesiones_masivas(
    datos: SesionesMasivasCreate,
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    coach_id = _coach_sesion_para_usuario(current_user, datos.coach_id)
    _validar_coach_sesion(db, coach_id)
    if datos.fecha_fin < datos.fecha_inicio:
        raise HTTPException(status_code=422, detail="La fecha final debe ser igual o posterior a la fecha inicial.")
    if (datos.fecha_fin - datos.fecha_inicio).days > 366:
        raise HTTPException(status_code=422, detail="El rango puede abarcar máximo 367 días.")

    sesiones = []
    fecha = datos.fecha_inicio
    while fecha <= datos.fecha_fin:
        if fecha.weekday() in datos.dias_semana:
            for categoria in datos.categorias:
                sesiones.append(models.SesionClaseModel(
                    categoria=categoria,
                    fecha_hora=datetime.combine(fecha, datos.hora),
                    duracion_minutos=datos.duracion_minutos,
                    descripcion=datos.descripcion,
                    coach_id=coach_id,
                ))
        fecha += timedelta(days=1)

    if not sesiones:
        raise HTTPException(status_code=422, detail="No hay fechas dentro del rango para los días seleccionados.")
    if len(sesiones) > 100:
        raise HTTPException(status_code=422, detail="Puedes crear máximo 100 sesiones a la vez.")

    db.add_all(sesiones)
    db.commit()
    for sesion in sesiones:
        db.refresh(sesion)
    return [_respuesta_sesion(db, sesion) for sesion in sesiones]


@router.put(
    "/{sesion_id}",
    response_model=SesionClaseResponse,
    dependencies=[Depends(exigir_roles("administrador", "entrenador"))],
)
def actualizar_sesion(
    sesion_id: int,
    datos: SesionClaseBase,
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    sesion = db.query(models.SesionClaseModel).filter(
        models.SesionClaseModel.id == sesion_id
    ).first()
    if not sesion:
        raise HTTPException(status_code=404, detail="La sesión no existe.")
    if current_user.rol == "entrenador" and sesion.coach_id != current_user.id:
        raise HTTPException(status_code=403, detail="Solo puedes modificar tus propias sesiones.")
    valores = datos.model_dump()
    valores["coach_id"] = _coach_sesion_para_usuario(current_user, datos.coach_id)
    _validar_coach_sesion(db, valores["coach_id"])
    for campo, valor in valores.items():
        setattr(sesion, campo, valor)
    db.commit()
    db.refresh(sesion)
    return _respuesta_sesion(db, sesion)


@router.delete(
    "/{sesion_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(exigir_roles("administrador", "entrenador"))],
)
def eliminar_sesion(
    sesion_id: int,
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    sesion = db.query(models.SesionClaseModel).filter(
        models.SesionClaseModel.id == sesion_id
    ).first()
    if not sesion:
        raise HTTPException(status_code=404, detail="La sesión no existe.")
    if current_user.rol == "entrenador" and sesion.coach_id != current_user.id:
        raise HTTPException(status_code=403, detail="Solo puedes eliminar tus propias sesiones.")
    db.delete(sesion)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
