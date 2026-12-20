from datetime import date
from decimal import Decimal
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import func
from sqlalchemy.orm import Session

import models
from database import get_db
from routers.auth import exigir_rol


router = APIRouter(
    prefix="/finanzas",
    tags=["Finanzas"],
    dependencies=[Depends(exigir_rol("administrador"))],
)

INGRESOS = {
    "Ingresos de actividades ordinarias",
    "Otros ingresos",
}
GASTOS = {
    "Costos de ventas y operación",
    "Gastos de administración y ventas",
    "Gastos financieros y otros",
}


class MovimientoCreate(BaseModel):
    tipo: Literal["Ingreso", "Gasto"]
    categoria: str = Field(..., min_length=1, max_length=50)
    concepto: str = Field(..., min_length=1, max_length=160)
    monto: Decimal = Field(..., gt=0, max_digits=10, decimal_places=2)
    fecha: date
    referencia: Optional[str] = Field(None, max_length=100)

    @field_validator("categoria", "concepto", mode="before")
    @classmethod
    def normalizar_textos(cls, value):
        return value.strip() if isinstance(value, str) else value

    @model_validator(mode="after")
    def validar_categoria(self):
        permitidas = INGRESOS if self.tipo == "Ingreso" else GASTOS
        if self.categoria not in permitidas:
            raise ValueError("La categoría no corresponde al tipo de movimiento.")
        if not self.concepto:
            raise ValueError("El concepto es obligatorio.")
        return self


class MovimientoResponse(MovimientoCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    pago_id: Optional[int]
    solicitud_kit_id: Optional[int]


def registrar_ingreso_pago(db: Session, pago: models.PagoModel) -> None:
    if not pago.id or db.query(models.MovimientoFinancieroModel.id).filter(
        models.MovimientoFinancieroModel.pago_id == pago.id
    ).first():
        return
    suscripcion = db.get(models.SuscripcionModel, pago.suscripcion_id)
    alumno = db.get(models.AlumnoModel, suscripcion.alumno_id) if suscripcion else None
    plan = db.get(models.PlanModel, pago.plan_id or (suscripcion.plan_id if suscripcion else None))
    concepto = "Pago de plan"
    if alumno and plan:
        concepto = f"Pago de plan {plan.nombre} · {alumno.nombre_completo}"
    db.add(models.MovimientoFinancieroModel(
        tipo="Ingreso",
        categoria="Ingresos de actividades ordinarias",
        concepto=concepto[:160],
        monto=pago.monto,
        fecha=pago.fecha_pago,
        referencia=pago.referencia,
        pago_id=pago.id,
    ))


def sincronizar_ingresos_historicos(db: Session) -> None:
    pagos_vinculados = db.query(models.MovimientoFinancieroModel.pago_id).filter(
        models.MovimientoFinancieroModel.pago_id.is_not(None)
    )
    pagos = db.query(models.PagoModel).filter(
        ~models.PagoModel.id.in_(pagos_vinculados)
    ).all()
    for pago in pagos:
        registrar_ingreso_pago(db, pago)
    if pagos:
        db.commit()


def _movimientos(db: Session) -> list[models.MovimientoFinancieroModel]:
    return db.query(models.MovimientoFinancieroModel).order_by(
        models.MovimientoFinancieroModel.fecha.desc(),
        models.MovimientoFinancieroModel.id.desc(),
    ).all()


@router.get("/categorias")
def listar_categorias():
    return {
        "ingresos": sorted(INGRESOS),
        "gastos": sorted(GASTOS),
        "referencia": "Clasificación práctica para contabilidad simplificada NIIF Grupo 3.",
    }


@router.get("/movimientos", response_model=list[MovimientoResponse])
def listar_movimientos(db: Session = Depends(get_db)):
    return _movimientos(db)


@router.post("/movimientos", response_model=MovimientoResponse, status_code=status.HTTP_201_CREATED)
def crear_movimiento(
    datos: MovimientoCreate,
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(exigir_rol("administrador")),
):
    movimiento = models.MovimientoFinancieroModel(
        **datos.model_dump(),
        creado_por=current_user.id,
    )
    db.add(movimiento)
    db.commit()
    db.refresh(movimiento)
    return movimiento


@router.delete("/movimientos/{movimiento_id}", status_code=status.HTTP_204_NO_CONTENT)
def eliminar_movimiento(movimiento_id: int, db: Session = Depends(get_db)):
    movimiento = db.get(models.MovimientoFinancieroModel, movimiento_id)
    if not movimiento:
        raise HTTPException(status_code=404, detail="El movimiento no existe.")
    if movimiento.pago_id is not None or movimiento.solicitud_kit_id is not None:
        raise HTTPException(status_code=409, detail="Los ingresos asociados a pagos no se pueden eliminar desde caja.")
    db.delete(movimiento)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/resumen")
def resumen_financiero(db: Session = Depends(get_db)):
    movimientos = _movimientos(db)
    ingresos = sum(
        (Decimal(str(item.monto)) for item in movimientos if item.tipo == "Ingreso"),
        Decimal("0"),
    )
    gastos = sum(
        (Decimal(str(item.monto)) for item in movimientos if item.tipo == "Gasto"),
        Decimal("0"),
    )
    categorias = {}
    for item in movimientos:
        resumen = categorias.setdefault(item.categoria, {"tipo": item.tipo, "total": Decimal("0")})
        resumen["total"] += Decimal(str(item.monto))
    return {
        "ingresos": ingresos,
        "gastos": gastos,
        "resultado_neto": ingresos - gastos,
        "por_categoria": [
            {"categoria": categoria, **totales}
            for categoria, totales in sorted(categorias.items())
        ],
    }
