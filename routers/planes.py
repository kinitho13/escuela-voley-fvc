from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, ConfigDict, Field, condecimal
from sqlalchemy.orm import Session

from database import get_db
from routers.auth import exigir_rol, get_current_user
import models

router = APIRouter(
    prefix="/planes",
    tags=["Planes"],
    dependencies=[Depends(get_current_user)],
)


class PlanCreate(BaseModel):
    nombre: str = Field(..., max_length=100)
    precio: condecimal(max_digits=10, decimal_places=2)  # type: ignore
    duracion_dias: int
    descripcion: Optional[str] = Field(None, max_length=255)


class PlanResponse(PlanCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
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
