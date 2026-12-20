from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from database import get_db
from routers.auth import (
    alumnos_accesibles,
    exigir_roles,
    get_current_user,
    puede_acceder_alumno,
)
import models

router = APIRouter(
    prefix="/asistencias",
    tags=["Asistencias"],
    dependencies=[Depends(get_current_user)],
)


class AsistenciaCreate(BaseModel):
    alumno_id: int
    sesion_id: Optional[int] = None
    fecha: date
    presente: bool
    observaciones: Optional[str] = Field(None, max_length=255)
    coach_id: Optional[int] = None


class AsistenciaResponse(AsistenciaCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int


@router.post(
    "/",
    response_model=AsistenciaResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(exigir_roles("administrador", "colaborador", "entrenador"))],
)
def registrar_asistencia(
    asistencia: AsistenciaCreate,
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    alumno = db.query(models.AlumnoModel).filter(models.AlumnoModel.id == asistencia.alumno_id).first()
    if not alumno:
        raise HTTPException(status_code=404, detail="Deportista no encontrado")
    if not puede_acceder_alumno(db, current_user, alumno.id):
        raise HTTPException(status_code=404, detail="Deportista no encontrado")

    sesion = _validar_sesion_asistencia(db, asistencia, alumno)
    if (
        current_user.rol == "entrenador"
        and sesion
        and sesion.coach_id not in {None, current_user.id}
    ):
        raise HTTPException(status_code=404, detail="La sesión no está asignada a este coach.")
    coach_id = sesion.coach_id if sesion and sesion.coach_id else (
        current_user.id if current_user.rol == "entrenador" else asistencia.coach_id
    )
    consulta = db.query(models.AsistenciaModel).filter(
        models.AsistenciaModel.alumno_id == asistencia.alumno_id,
    )
    if asistencia.sesion_id is None:
        consulta = consulta.filter(
            models.AsistenciaModel.sesion_id.is_(None),
            models.AsistenciaModel.fecha == asistencia.fecha,
        )
    else:
        consulta = consulta.filter(models.AsistenciaModel.sesion_id == asistencia.sesion_id)
    db_asistencia = consulta.first()
    if db_asistencia is None and sesion is not None:
        sesiones_mismo_dia = db.query(models.SesionClaseModel.id).filter(
            models.SesionClaseModel.categoria == alumno.categoria,
            func.date(models.SesionClaseModel.fecha_hora) == asistencia.fecha,
        ).count()
        if sesiones_mismo_dia == 1:
            db_asistencia = db.query(models.AsistenciaModel).filter(
                models.AsistenciaModel.alumno_id == asistencia.alumno_id,
                models.AsistenciaModel.fecha == asistencia.fecha,
                models.AsistenciaModel.sesion_id.is_(None),
            ).first()
            if db_asistencia:
                db_asistencia.sesion_id = sesion.id
    if db_asistencia:
        db_asistencia.presente = asistencia.presente
        db_asistencia.observaciones = asistencia.observaciones
        db_asistencia.coach_id = coach_id
        db.commit()
        db.refresh(db_asistencia)
        return db_asistencia

    db_asistencia = models.AsistenciaModel(
        alumno_id=asistencia.alumno_id,
        sesion_id=asistencia.sesion_id,
        fecha=asistencia.fecha,
        presente=asistencia.presente,
        observaciones=asistencia.observaciones,
        coach_id=coach_id,
    )
    db.add(db_asistencia)
    db.commit()
    db.refresh(db_asistencia)
    return db_asistencia


@router.put(
    "/{asistencia_id}",
    response_model=AsistenciaResponse,
    dependencies=[Depends(exigir_roles("administrador", "colaborador", "entrenador"))],
)
def actualizar_asistencia(
    asistencia_id: int,
    asistencia: AsistenciaCreate,
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    db_asistencia = db.query(models.AsistenciaModel).filter(
        models.AsistenciaModel.id == asistencia_id
    ).first()
    if not db_asistencia:
        raise HTTPException(status_code=404, detail="La asistencia no existe.")
    if not puede_acceder_alumno(db, current_user, db_asistencia.alumno_id):
        raise HTTPException(status_code=404, detail="La asistencia no existe.")

    alumno = db.query(models.AlumnoModel).filter(
        models.AlumnoModel.id == asistencia.alumno_id
    ).first()
    if not alumno:
        raise HTTPException(status_code=404, detail="Deportista no encontrado")
    if not puede_acceder_alumno(db, current_user, alumno.id):
        raise HTTPException(status_code=404, detail="Deportista no encontrado")

    sesion = _validar_sesion_asistencia(db, asistencia, alumno)
    if (
        current_user.rol == "entrenador"
        and sesion
        and sesion.coach_id not in {None, current_user.id}
    ):
        raise HTTPException(status_code=404, detail="La sesión no está asignada a este coach.")
    coach_id = sesion.coach_id if sesion and sesion.coach_id else (
        current_user.id if current_user.rol == "entrenador" else asistencia.coach_id
    )
    duplicada_query = db.query(models.AsistenciaModel.id).filter(
        models.AsistenciaModel.alumno_id == asistencia.alumno_id,
        models.AsistenciaModel.id != asistencia_id,
    )
    if asistencia.sesion_id is None:
        duplicada_query = duplicada_query.filter(
            models.AsistenciaModel.sesion_id.is_(None),
            models.AsistenciaModel.fecha == asistencia.fecha,
        )
    else:
        duplicada_query = duplicada_query.filter(
            models.AsistenciaModel.sesion_id == asistencia.sesion_id,
        )
    duplicada = duplicada_query.first()
    if duplicada:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ya existe una asistencia para este deportista en esa fecha.",
        )

    db_asistencia.alumno_id = asistencia.alumno_id
    db_asistencia.sesion_id = asistencia.sesion_id
    db_asistencia.fecha = asistencia.fecha
    db_asistencia.presente = asistencia.presente
    db_asistencia.observaciones = asistencia.observaciones
    db_asistencia.coach_id = coach_id
    db.commit()
    db.refresh(db_asistencia)
    return db_asistencia


def _validar_sesion_asistencia(db: Session, asistencia: AsistenciaCreate, alumno: models.AlumnoModel):
    if asistencia.sesion_id is None:
        return None
    sesion = db.get(models.SesionClaseModel, asistencia.sesion_id)
    if not sesion:
        raise HTTPException(status_code=404, detail="La sesión no existe.")
    if sesion.categoria != alumno.categoria:
        raise HTTPException(status_code=422, detail="La sesión no corresponde a la categoría del deportista.")
    if sesion.fecha_hora.date() != asistencia.fecha:
        raise HTTPException(status_code=422, detail="La fecha no coincide con la sesión seleccionada.")
    return sesion


@router.get("/", response_model=List[AsistenciaResponse])
def listar_asistencias(
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    consulta = db.query(models.AsistenciaModel)
    accesibles = alumnos_accesibles(db, current_user)
    if accesibles is not None:
        consulta = consulta.filter(models.AsistenciaModel.alumno_id.in_(accesibles))
    return consulta.order_by(models.AsistenciaModel.fecha.desc()).offset(skip).limit(limit).all()


@router.get("/resumen")
def resumen_asistencias(
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    consulta = db.query(
        models.AsistenciaModel.alumno_id,
        func.count(models.AsistenciaModel.id),
    ).filter(models.AsistenciaModel.presente.is_(True))
    accesibles = alumnos_accesibles(db, current_user)
    if accesibles is not None:
        consulta = consulta.filter(models.AsistenciaModel.alumno_id.in_(accesibles))
    resultados = consulta.group_by(models.AsistenciaModel.alumno_id).all()
    return [
        {"alumno_id": alumno_id, "total_asistencias": total}
        for alumno_id, total in resultados
    ]
