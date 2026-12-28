from datetime import date, datetime, time, timezone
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
    bloqueado: bool = False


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
    movimientos = _movimientos(db)
    pago_ids = [item.pago_id for item in movimientos if item.pago_id is not None]
    pagos_wompi = set()
    if pago_ids:
        pagos_wompi = {
            pago_id
            for (pago_id,) in db.query(models.TransaccionWompiModel.pago_id).filter(
                models.TransaccionWompiModel.pago_id.in_(pago_ids)
            ).all()
        }
    return [
        {
            **MovimientoResponse.model_validate(item).model_dump(),
            "bloqueado": item.pago_id in pagos_wompi,
        }
        for item in movimientos
    ]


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


@router.put("/movimientos/{movimiento_id}", response_model=MovimientoResponse)
def actualizar_movimiento(
    movimiento_id: int,
    datos: MovimientoCreate,
    db: Session = Depends(get_db),
):
    movimiento = db.query(models.MovimientoFinancieroModel).filter(
        models.MovimientoFinancieroModel.id == movimiento_id
    ).with_for_update().first()
    if not movimiento:
        raise HTTPException(status_code=404, detail="El movimiento no existe.")

    pago = None
    solicitud_kit = None
    if movimiento.pago_id is not None:
        pago = db.get(models.PagoModel, movimiento.pago_id)
        if not pago:
            raise HTTPException(status_code=409, detail="No se encontró el pago asociado.")
        if db.query(models.TransaccionWompiModel.id).filter(
            models.TransaccionWompiModel.pago_id == pago.id
        ).first():
            raise HTTPException(
                status_code=409,
                detail="Los pagos confirmados por Wompi no se pueden editar desde caja.",
            )
        if datos.tipo != "Ingreso":
            raise HTTPException(status_code=409, detail="Un pago asociado debe permanecer como ingreso.")
        if datos.monto != pago.monto:
            suscripcion = db.get(models.SuscripcionModel, pago.suscripcion_id)
            plan = db.get(models.PlanModel, suscripcion.plan_id) if suscripcion else None
            if not suscripcion or not plan:
                raise HTTPException(status_code=409, detail="No se encontró el plan o la membresía asociados al pago.")
            from billing import calcular_saldo_suscripcion

            saldo = calcular_saldo_suscripcion(db, suscripcion, plan)
            saldo_disponible = max(
                saldo["total_debido"] - (saldo["total_pagado"] - pago.monto),
                Decimal("0"),
            )
            if datos.monto > saldo_disponible:
                raise HTTPException(
                    status_code=400,
                    detail=f"El pago no puede superar el saldo de {saldo_disponible}.",
                )
            if (
                (suscripcion.fecha_fin < date.today() or saldo["recargo_extemporaneo"] > 0)
                and datos.monto != saldo_disponible
            ):
                raise HTTPException(
                    status_code=400,
                    detail=f"El pago extemporáneo debe ser exactamente de {saldo_disponible}, incluido el recargo de $10.000.",
                )
    elif movimiento.solicitud_kit_id is not None:
        solicitud_kit = db.query(models.SolicitudKitModel).filter(
            models.SolicitudKitModel.id == movimiento.solicitud_kit_id
        ).with_for_update().first()
        if not solicitud_kit:
            raise HTTPException(status_code=409, detail="No se encontró la compra de kit asociada.")
        if datos.tipo != "Ingreso":
            raise HTTPException(status_code=409, detail="Una compra asociada debe permanecer como ingreso.")

    for campo, valor in datos.model_dump().items():
        setattr(movimiento, campo, valor)
    if pago:
        pago.monto = datos.monto
        pago.fecha_pago = datos.fecha
        pago.referencia = datos.referencia
    if solicitud_kit:
        solicitud_kit.monto = datos.monto
        solicitud_kit.referencia = datos.referencia
        hora_revision = solicitud_kit.revisado_en.timetz() if solicitud_kit.revisado_en else time.min
        if hora_revision.tzinfo is None:
            hora_revision = hora_revision.replace(tzinfo=timezone.utc)
        solicitud_kit.revisado_en = datetime.combine(datos.fecha, hora_revision)
    db.commit()
    db.refresh(movimiento)
    return movimiento


@router.delete("/movimientos/{movimiento_id}", status_code=status.HTTP_204_NO_CONTENT)
def eliminar_movimiento(movimiento_id: int, db: Session = Depends(get_db)):
    movimiento = db.query(models.MovimientoFinancieroModel).filter(
        models.MovimientoFinancieroModel.id == movimiento_id
    ).with_for_update().first()
    if not movimiento:
        raise HTTPException(status_code=404, detail="El movimiento no existe.")

    if movimiento.pago_id is not None:
        pago = db.get(models.PagoModel, movimiento.pago_id)
        if not pago:
            raise HTTPException(status_code=409, detail="No se encontró el pago asociado.")
        if db.query(models.TransaccionWompiModel.id).filter(
            models.TransaccionWompiModel.pago_id == pago.id
        ).first():
            raise HTTPException(
                status_code=409,
                detail="Los pagos confirmados por Wompi no se pueden eliminar del historial de transacciones.",
            )
        solicitud_pago = db.query(models.SolicitudPagoModel).filter(
            models.SolicitudPagoModel.pago_id == pago.id
        ).with_for_update().first()
        if solicitud_pago:
            solicitud_pago.estado = "Pendiente"
            solicitud_pago.pago_id = None
            solicitud_pago.revisado_por = None
            solicitud_pago.revisado_en = None
            solicitud_pago.observacion_admin = None
        db.delete(movimiento)
        db.flush()
        db.delete(pago)
        db.commit()
        return Response(status_code=status.HTTP_204_NO_CONTENT)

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
