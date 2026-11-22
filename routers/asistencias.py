from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from database import get_db
from routers.auth import get_current_user
import models

router = APIRouter(prefix="/asistencias", tags=["Asistencias"])


class AsistenciaCreate(BaseModel):
    alumno_id: int
    fecha: date
    presente: bool
    observaciones: Optional[str] = Field(None, max_length=255)


class AsistenciaResponse(AsistenciaCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int


@router.post("/", response_model=AsistenciaResponse, status_code=status.HTTP_201_CREATED)
def registrar_asistencia(
    asistencia: AsistenciaCreate,
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    alumno = db.query(models.AlumnoModel).filter(models.AlumnoModel.id == asistencia.alumno_id).first()
    if not alumno:
        raise HTTPException(status_code=404, detail="Alumno no encontrado")

    db_asistencia = db.query(models.AsistenciaModel).filter(
        models.AsistenciaModel.alumno_id == asistencia.alumno_id,
        models.AsistenciaModel.fecha == asistencia.fecha,
    ).first()
    if db_asistencia:
        db_asistencia.presente = asistencia.presente
        db_asistencia.observaciones = asistencia.observaciones
        db.commit()
        db.refresh(db_asistencia)
        return db_asistencia

    db_asistencia = models.AsistenciaModel(
        alumno_id=asistencia.alumno_id,
        fecha=asistencia.fecha,
        presente=asistencia.presente,
        observaciones=asistencia.observaciones,
    )
    db.add(db_asistencia)
    db.commit()
    db.refresh(db_asistencia)
    return db_asistencia


@router.put("/{asistencia_id}", response_model=AsistenciaResponse)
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

    alumno = db.query(models.AlumnoModel).filter(
        models.AlumnoModel.id == asistencia.alumno_id
    ).first()
    if not alumno:
        raise HTTPException(status_code=404, detail="Alumno no encontrado")

    duplicada = db.query(models.AsistenciaModel.id).filter(
        models.AsistenciaModel.alumno_id == asistencia.alumno_id,
        models.AsistenciaModel.fecha == asistencia.fecha,
        models.AsistenciaModel.id != asistencia_id,
    ).first()
    if duplicada:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ya existe una asistencia para este alumno en esa fecha.",
        )

    db_asistencia.alumno_id = asistencia.alumno_id
    db_asistencia.fecha = asistencia.fecha
    db_asistencia.presente = asistencia.presente
    db_asistencia.observaciones = asistencia.observaciones
    db.commit()
    db.refresh(db_asistencia)
    return db_asistencia


@router.get("/", response_model=List[AsistenciaResponse])
def listar_asistencias(
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    asistencias = db.query(models.AsistenciaModel).offset(skip).limit(limit).all()
    return asistencias


@router.get("/resumen")
def resumen_asistencias(
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    resultados = (
        db.query(models.AsistenciaModel.alumno_id, func.count(models.AsistenciaModel.id))
        .filter(models.AsistenciaModel.presente.is_(True))
        .group_by(models.AsistenciaModel.alumno_id)
        .all()
    )
    return [
        {"alumno_id": alumno_id, "total_asistencias": total}
        for alumno_id, total in resultados
    ]
