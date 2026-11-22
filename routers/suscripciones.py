from datetime import date, timedelta
from decimal import Decimal
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func
from sqlalchemy.orm import Session

from database import get_db
from routers.auth import get_current_user
import models

router = APIRouter(
    prefix="/suscripciones",
    tags=["Suscripciones"],
    dependencies=[Depends(get_current_user)],
)


def estado_actual(fecha_fin: date) -> str:
    return "Vencida" if fecha_fin < date.today() else "Activa"


def actualizar_estados_vencidos(db: Session) -> List[models.SuscripcionModel]:
    suscripciones = db.query(models.SuscripcionModel).all()
    cambios = False
    for suscripcion in suscripciones:
        estado = estado_actual(suscripcion.fecha_fin)
        if suscripcion.estado != estado:
            suscripcion.estado = estado
            cambios = True
    if cambios:
        db.commit()
    return suscripciones


def respuestas_suscripciones(
    db: Session,
    suscripciones: List[models.SuscripcionModel],
) -> List["SuscripcionResponse"]:
    if not suscripciones:
        return []

    suscripcion_ids = [suscripcion.id for suscripcion in suscripciones]
    planes = {
        plan.id: plan
        for plan in db.query(models.PlanModel).filter(
            models.PlanModel.id.in_([suscripcion.plan_id for suscripcion in suscripciones])
        ).all()
    }
    pagos_por_periodo = {
        (suscripcion_id, plan_id, periodo_inicio, periodo_fin): Decimal(str(total or 0))
        for suscripcion_id, plan_id, periodo_inicio, periodo_fin, total in db.query(
            models.PagoModel.suscripcion_id,
            models.PagoModel.plan_id,
            models.PagoModel.periodo_inicio,
            models.PagoModel.periodo_fin,
            func.sum(models.PagoModel.monto),
        ).filter(
            models.PagoModel.suscripcion_id.in_(suscripcion_ids)
        ).group_by(
            models.PagoModel.suscripcion_id,
            models.PagoModel.plan_id,
            models.PagoModel.periodo_inicio,
            models.PagoModel.periodo_fin,
        ).all()
    }

    respuestas = []
    for suscripcion in suscripciones:
        plan = planes.get(suscripcion.plan_id)
        if not plan:
            raise HTTPException(status_code=409, detail="La membresía tiene un plan inexistente.")

        precio = Decimal(str(plan.precio or 0))
        total_pagado = pagos_por_periodo.get(
            (suscripcion.id, suscripcion.plan_id, suscripcion.fecha_inicio, suscripcion.fecha_fin),
            Decimal("0"),
        )
        saldo = max(precio - total_pagado, Decimal("0"))
        if precio <= 0:
            estado_pago = "Cortesía"
            total_pagado = Decimal("0")
        elif total_pagado >= precio:
            estado_pago = "Pagada"
        elif total_pagado > 0:
            estado_pago = "Abono"
        else:
            estado_pago = "Pendiente de pago"

        respuestas.append(SuscripcionResponse(
            id=suscripcion.id,
            alumno_id=suscripcion.alumno_id,
            plan_id=suscripcion.plan_id,
            fecha_inicio=suscripcion.fecha_inicio,
            fecha_fin=suscripcion.fecha_fin,
            estado=suscripcion.estado,
            estado_pago=estado_pago,
            total_pagado=total_pagado,
            saldo_pendiente=saldo,
        ))
    return respuestas


class SuscripcionCreate(BaseModel):
    alumno_id: int
    plan_id: int
    fecha_inicio: date
    fecha_fin: date


class SuscripcionResponse(SuscripcionCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    estado: str
    estado_pago: str
    total_pagado: Decimal
    saldo_pendiente: Decimal


@router.post("/", response_model=SuscripcionResponse, status_code=201)
def crear_suscripcion(suscripcion: SuscripcionCreate, db: Session = Depends(get_db)):
    alumno = db.query(models.AlumnoModel).filter(models.AlumnoModel.id == suscripcion.alumno_id).first()
    if not alumno:
        raise HTTPException(status_code=404, detail="El alumno especificado no existe.")

    plan = db.query(models.PlanModel).filter(models.PlanModel.id == suscripcion.plan_id).first()
    if not plan:
        raise HTTPException(status_code=404, detail="El plan especificado no existe.")

    nueva_suscripcion = models.SuscripcionModel(**suscripcion.model_dump())
    nueva_suscripcion.estado = estado_actual(nueva_suscripcion.fecha_fin)
    db.add(nueva_suscripcion)
    db.commit()
    db.refresh(nueva_suscripcion)
    return respuestas_suscripciones(db, [nueva_suscripcion])[0]


@router.put("/{suscripcion_id}", response_model=SuscripcionResponse)
def actualizar_suscripcion(
    suscripcion_id: int,
    suscripcion: SuscripcionCreate,
    db: Session = Depends(get_db),
):
    suscripcion_db = db.query(models.SuscripcionModel).filter(
        models.SuscripcionModel.id == suscripcion_id
    ).first()
    if not suscripcion_db:
        raise HTTPException(status_code=404, detail="La suscripción no existe.")

    alumno = db.query(models.AlumnoModel).filter(
        models.AlumnoModel.id == suscripcion.alumno_id
    ).first()
    if not alumno:
        raise HTTPException(status_code=404, detail="El alumno especificado no existe.")

    plan = db.query(models.PlanModel).filter(models.PlanModel.id == suscripcion.plan_id).first()
    if not plan:
        raise HTTPException(status_code=404, detail="El plan especificado no existe.")

    for field, value in suscripcion.model_dump().items():
        setattr(suscripcion_db, field, value)
    suscripcion_db.estado = estado_actual(suscripcion_db.fecha_fin)
    db.commit()
    db.refresh(suscripcion_db)
    return respuestas_suscripciones(db, [suscripcion_db])[0]


@router.post("/{suscripcion_id}/renovar", response_model=SuscripcionResponse)
def renovar_suscripcion(suscripcion_id: int, db: Session = Depends(get_db)):
    suscripcion = db.query(models.SuscripcionModel).filter(
        models.SuscripcionModel.id == suscripcion_id
    ).first()
    if not suscripcion:
        raise HTTPException(status_code=404, detail="La suscripción no existe.")

    plan = db.query(models.PlanModel).filter(
        models.PlanModel.id == suscripcion.plan_id
    ).first()
    if not plan:
        raise HTTPException(status_code=409, detail="La membresía tiene un plan inexistente.")

    suscripcion.fecha_inicio = max(date.today(), suscripcion.fecha_fin + timedelta(days=1))
    suscripcion.fecha_fin = suscripcion.fecha_inicio + timedelta(days=plan.duracion_dias)
    suscripcion.estado = estado_actual(suscripcion.fecha_fin)
    db.commit()
    db.refresh(suscripcion)
    return respuestas_suscripciones(db, [suscripcion])[0]


@router.get("/", response_model=List[SuscripcionResponse])
def listar_suscripciones(db: Session = Depends(get_db)):
    return respuestas_suscripciones(db, actualizar_estados_vencidos(db))


@router.get("/alertas")
def alertas_suscripciones(
    dias: int = Query(default=3, ge=0, le=90),
    db: Session = Depends(get_db),
):
    suscripciones = actualizar_estados_vencidos(db)
    respuestas = respuestas_suscripciones(db, suscripciones)
    alumnos = {
        alumno.id: alumno.nombre_completo
        for alumno in db.query(models.AlumnoModel).all()
    }
    planes = {
        plan.id: plan.nombre
        for plan in db.query(models.PlanModel).all()
    }
    hoy = date.today()
    alertas = []
    for suscripcion in respuestas:
        dias_restantes = (suscripcion.fecha_fin - hoy).days
        motivos = []
        if suscripcion.saldo_pendiente > 0:
            motivos.append("Pendiente de pago")
        if suscripcion.estado == "Vencida":
            motivos.append("Renovar membresía")
        elif 0 <= dias_restantes <= dias:
            motivos.append("Próximo vencimiento")
        if motivos:
            alertas.append({
                "suscripcion_id": suscripcion.id,
                "alumno_id": suscripcion.alumno_id,
                "alumno": alumnos.get(suscripcion.alumno_id, "Sin nombre"),
                "plan": planes.get(suscripcion.plan_id, "Sin plan"),
                "fecha_fin": suscripcion.fecha_fin,
                "dias_restantes": dias_restantes,
                "estado_pago": suscripcion.estado_pago,
                "saldo_pendiente": suscripcion.saldo_pendiente,
                "motivos": motivos,
            })
    return {"dias_aviso": dias, "total": len(alertas), "alertas": alertas}
