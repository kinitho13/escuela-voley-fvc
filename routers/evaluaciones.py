from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Column, Date, ForeignKey, Integer, String
from sqlalchemy.orm import Session

from database import Base, get_db
from routers.auth import (
    alumnos_accesibles,
    exigir_rol,
    exigir_roles,
    get_current_user,
    puede_acceder_alumno,
)
import models


class Evaluacion(Base):
    """Tabla nueva: main.py la crea sola con Base.metadata.create_all."""
    __tablename__ = "evaluaciones"

    id = Column(Integer, primary_key=True, index=True)
    alumno_id = Column(Integer, ForeignKey("alumnos.id"), nullable=False, index=True)
    fecha = Column(Date, nullable=False)
    recepcion = Column(Integer, nullable=False)
    voleo = Column(Integer, nullable=False)
    saque = Column(Integer, nullable=False)
    remate = Column(Integer, nullable=False)
    bloqueo = Column(Integer, nullable=False)
    fisico = Column(Integer, nullable=False)
    observaciones = Column(String(255), nullable=True)


router = APIRouter(
    prefix="/evaluaciones",
    tags=["Evaluaciones"],
    dependencies=[Depends(get_current_user)],
)


class EvaluacionCreate(BaseModel):
    alumno_id: int
    fecha: date
    recepcion: int = Field(..., ge=9, le=100)
    voleo: int = Field(..., ge=9, le=100)
    saque: int = Field(..., ge=9, le=100)
    remate: int = Field(..., ge=9, le=100)
    bloqueo: int = Field(..., ge=9, le=100)
    fisico: int = Field(..., ge=9, le=100)
    observaciones: Optional[str] = Field(None, max_length=255)


class EvaluacionResponse(EvaluacionCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int


class MedidaAntropometricaCreate(BaseModel):
    alumno_id: int
    fecha: date
    estatura_cm: float = Field(..., gt=0, le=300)
    peso_kg: float = Field(..., gt=0, le=400)
    masa_grasa_pct: float = Field(..., ge=0, le=100)
    observaciones: Optional[str] = Field(None, max_length=255)


class MedidaAntropometricaResponse(MedidaAntropometricaCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    imc: float


@router.post(
    "/",
    response_model=EvaluacionResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(exigir_roles("administrador", "colaborador", "entrenador"))],
)
def crear_evaluacion(
    evaluacion: EvaluacionCreate,
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    alumno = db.query(models.AlumnoModel).filter(models.AlumnoModel.id == evaluacion.alumno_id).first()
    if not alumno:
        raise HTTPException(status_code=404, detail="Deportista no encontrado")
    if not puede_acceder_alumno(db, current_user, alumno.id):
        raise HTTPException(status_code=404, detail="Deportista no encontrado")
    nueva = Evaluacion(**evaluacion.model_dump())
    db.add(nueva)
    db.commit()
    db.refresh(nueva)
    return nueva


@router.get("/", response_model=List[EvaluacionResponse])
def listar_evaluaciones(
    skip: int = 0,
    limit: int = 500,
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    consulta = db.query(Evaluacion)
    accesibles = alumnos_accesibles(db, current_user)
    if accesibles is not None:
        consulta = consulta.filter(Evaluacion.alumno_id.in_(accesibles))
    return consulta.order_by(Evaluacion.fecha, Evaluacion.id).offset(skip).limit(limit).all()


@router.post(
    "/antropometricas",
    response_model=MedidaAntropometricaResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(exigir_roles("administrador", "colaborador", "entrenador"))],
)
def crear_medida_antropometrica(
    medida: MedidaAntropometricaCreate,
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    alumno = db.query(models.AlumnoModel).filter(models.AlumnoModel.id == medida.alumno_id).first()
    if not alumno:
        raise HTTPException(status_code=404, detail="Deportista no encontrado")
    if not puede_acceder_alumno(db, current_user, alumno.id):
        raise HTTPException(status_code=404, detail="Deportista no encontrado")
    estatura_m = medida.estatura_cm / 100
    imc = round(medida.peso_kg / (estatura_m * estatura_m), 2)
    nueva = models.MedidaAntropometricaModel(
        alumno_id=medida.alumno_id,
        fecha=medida.fecha,
        estatura_cm=medida.estatura_cm,
        peso_kg=medida.peso_kg,
        masa_grasa_pct=medida.masa_grasa_pct,
        imc=imc,
        observaciones=medida.observaciones,
    )
    db.add(nueva)
    db.commit()
    db.refresh(nueva)
    return nueva


@router.get("/antropometricas", response_model=list[MedidaAntropometricaResponse])
def listar_medidas_antropometricas(
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    consulta = db.query(models.MedidaAntropometricaModel)
    accesibles = alumnos_accesibles(db, current_user)
    if accesibles is not None:
        consulta = consulta.filter(models.MedidaAntropometricaModel.alumno_id.in_(accesibles))
    return consulta.order_by(
        models.MedidaAntropometricaModel.fecha,
        models.MedidaAntropometricaModel.id,
    ).all()


@router.delete(
    "/{evaluacion_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(exigir_rol("administrador"))],
)
def eliminar_evaluacion(evaluacion_id: int, db: Session = Depends(get_db)):
    evaluacion = db.query(Evaluacion).filter(Evaluacion.id == evaluacion_id).first()
    if not evaluacion:
        raise HTTPException(status_code=404, detail="La evaluación no existe.")
    db.delete(evaluacion)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)