from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, ConfigDict, Field, condecimal
from sqlalchemy.orm import Session

from database import get_db
from routers.auth import exigir_rol, exigir_roles
import models

router = APIRouter(
    prefix="/planes",
    tags=["Planes"],
    dependencies=[Depends(exigir_roles("administrador", "colaborador"))],
)


class PlanCreate(BaseModel):
    nombre: str = Field(..., max_length=100)
    precio: condecimal(max_digits=10, decimal_places=2, ge=0)  # type: ignore
    duracion_dias: int = Field(..., gt=0)
    descripcion: Optional[str] = Field(None, max_length=255)


class PlanResponse(PlanCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    activo: bool


class PlanEstadoUpdate(BaseModel):
    activo: bool


@router.post(
    "/",
    response_model=PlanResponse,
    status_code=201,
    dependencies=[Depends(exigir_rol("administrador"))],
)
def crear_plan(plan: PlanCreate, db: Session = Depends(get_db)):
    nuevo_plan = models.PlanModel(**plan.model_dump())
    db.add(nuevo_plan)
    db.commit()
    db.refresh(nuevo_plan)
    return nuevo_plan


@router.get("/", response_model=List[PlanResponse])
def listar_planes(db: Session = Depends(get_db)):
    return db.query(models.PlanModel).all()


@router.patch(
    "/{plan_id}/estado",
    response_model=PlanResponse,
    dependencies=[Depends(exigir_rol("administrador"))],
)
def actualizar_estado_plan(
    plan_id: int,
    datos: PlanEstadoUpdate,
    db: Session = Depends(get_db),
):
    plan = db.query(models.PlanModel).filter(models.PlanModel.id == plan_id).first()
    if not plan:
        raise HTTPException(status_code=404, detail="El plan no existe.")

    plan.activo = datos.activo
    db.commit()
    db.refresh(plan)
    return plan


@router.put(
    "/{plan_id}",
    response_model=PlanResponse,
    dependencies=[Depends(exigir_rol("administrador"))],
)
def actualizar_plan(plan_id: int, datos: PlanCreate, db: Session = Depends(get_db)):
    plan = db.query(models.PlanModel).filter(models.PlanModel.id == plan_id).first()
    if not plan:
        raise HTTPException(status_code=404, detail="El plan no existe.")

    for campo, valor in datos.model_dump().items():
        setattr(plan, campo, valor)
    db.commit()
    db.refresh(plan)
    return plan


@router.delete(
    "/{plan_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(exigir_rol("administrador"))],
)
def eliminar_plan(plan_id: int, db: Session = Depends(get_db)):
    plan = db.query(models.PlanModel).filter(models.PlanModel.id == plan_id).first()
    if not plan:
        raise HTTPException(status_code=404, detail="El plan no existe.")

    tiene_suscripciones = db.query(models.SuscripcionModel.id).filter(
        models.SuscripcionModel.plan_id == plan_id
    ).first()
    if tiene_suscripciones:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No se puede eliminar el plan porque tiene suscripciones registradas.",
        )

    db.delete(plan)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
