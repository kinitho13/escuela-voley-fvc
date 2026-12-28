from datetime import date, timedelta
from decimal import Decimal
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, model_validator
from sqlalchemy import func
from sqlalchemy.orm import Session

from database import get_db
from billing import (
    RECARGO_EXTEMPORANEO,
    calcular_saldo_suscripcion,
    sincronizar_suspension_por_mora,
)
from routers.auth import alumnos_vinculados, exigir_roles, get_current_user
import models

router = APIRouter(
    prefix="/suscripciones",
    tags=["Suscripciones"],
    dependencies=[Depends(exigir_roles("administrador", "colaborador"))],
)
portal_router = APIRouter(prefix="/portal", tags=["Portal de acudientes"])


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

        precio = Decimal(str(
            suscripcion.precio_acordado
            if suscripcion.precio_acordado is not None
            else plan.precio or 0
        ))
        total_pagado = pagos_por_periodo.get(
            (suscripcion.id, suscripcion.plan_id, suscripcion.fecha_inicio, suscripcion.fecha_fin),
            Decimal("0"),
        )
        recargo = Decimal(str(suscripcion.recargo_extemporaneo or 0))
        if precio > 0 and suscripcion.fecha_fin < date.today() and total_pagado < precio:
            recargo = max(recargo, RECARGO_EXTEMPORANEO)
        total_debido = precio + recargo
        saldo = max(total_debido - total_pagado, Decimal("0"))
        if precio <= 0:
            estado_pago = "Cortesía"
            total_pagado = Decimal("0")
        elif total_pagado >= total_debido:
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
            corte_dia=suscripcion.corte_dia,
            estado=suscripcion.estado,
            estado_pago=estado_pago,
            total_pagado=total_pagado,
            saldo_pendiente=saldo,
            recargo_extemporaneo=recargo,
        ))
    return respuestas


class SuscripcionCreate(BaseModel):
    alumno_id: int
    plan_id: int
    fecha_inicio: date
    fecha_fin: date
    corte_dia: Optional[Literal[1, 15]] = None

    @model_validator(mode="after")
    def fecha_fin_respeta_corte(self):
        if self.corte_dia is not None and self.fecha_fin.day != self.corte_dia:
            raise ValueError("La fecha final debe coincidir con el día de corte seleccionado.")
        return self


class SuscripcionResponse(SuscripcionCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    corte_dia: Optional[int]
    estado: str
    estado_pago: str
    total_pagado: Decimal
    saldo_pendiente: Decimal
    recargo_extemporaneo: Decimal


class ObligacionAcudiente(BaseModel):
    suscripcion_id: int
    alumno_id: int
    alumno: str
    plan: str
    fecha_inicio: date
    fecha_fin: date
    corte_dia: Optional[int] = None
    recargo_extemporaneo: Decimal
    estado: str
    estado_pago: str
    saldo_pendiente: Decimal


@portal_router.get("/mis-obligaciones", response_model=list[ObligacionAcudiente])
def mis_obligaciones(
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    if current_user.rol not in {"alumno", "acudiente"}:
        raise HTTPException(status_code=403, detail="Este resumen es solo para deportistas y acudientes.")

    vinculados = alumnos_vinculados(db, current_user) or []
    if not vinculados:
        return []

    suscripciones = db.query(models.SuscripcionModel).filter(
        models.SuscripcionModel.alumno_id.in_(vinculados)
    ).order_by(models.SuscripcionModel.fecha_fin.desc()).all()
    saldos = respuestas_suscripciones(db, suscripciones)
    alumnos = {
        alumno.id: alumno.nombre_completo
        for alumno in db.query(models.AlumnoModel).filter(
            models.AlumnoModel.id.in_(vinculados)
        ).all()
    }
    planes = {
        plan.id: plan.nombre
        for plan in db.query(models.PlanModel).filter(
            models.PlanModel.id.in_({suscripcion.plan_id for suscripcion in suscripciones})
        ).all()
    } if suscripciones else {}

    return [
        ObligacionAcudiente(
            suscripcion_id=suscripcion.id,
            alumno_id=suscripcion.alumno_id,
            alumno=alumnos[suscripcion.alumno_id],
            plan=planes[suscripcion.plan_id],
            fecha_inicio=suscripcion.fecha_inicio,
            fecha_fin=suscripcion.fecha_fin,
            corte_dia=suscripcion.corte_dia,
            recargo_extemporaneo=saldo.recargo_extemporaneo,
            estado=estado_actual(suscripcion.fecha_fin),
            estado_pago=saldo.estado_pago,
            saldo_pendiente=saldo.saldo_pendiente,
        )
        for suscripcion, saldo in zip(suscripciones, saldos)
        if saldo.saldo_pendiente > 0
    ]


@router.post("/", response_model=SuscripcionResponse, status_code=201)
def crear_suscripcion(suscripcion: SuscripcionCreate, db: Session = Depends(get_db)):
    alumno = db.query(models.AlumnoModel).filter(models.AlumnoModel.id == suscripcion.alumno_id).first()
    if not alumno:
        raise HTTPException(status_code=404, detail="El deportista especificado no existe.")

    plan = db.query(models.PlanModel).filter(models.PlanModel.id == suscripcion.plan_id).first()
    if not plan:
        raise HTTPException(status_code=404, detail="El plan especificado no existe.")
    if plan.activo is False:
        raise HTTPException(
            status_code=409,
            detail="El plan está desactivado y no se puede asignar a una nueva membresía.",
        )

    nueva_suscripcion = models.SuscripcionModel(
        **suscripcion.model_dump(),
        precio_acordado=plan.precio,
        duracion_acordada=plan.duracion_dias,
        recargo_extemporaneo=0,
    )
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
        raise HTTPException(status_code=404, detail="El deportista especificado no existe.")

    plan = db.query(models.PlanModel).filter(models.PlanModel.id == suscripcion.plan_id).first()
    if not plan:
        raise HTTPException(status_code=404, detail="El plan especificado no existe.")

    cambiar_plan = suscripcion_db.plan_id != suscripcion.plan_id
    if cambiar_plan and plan.activo is False:
        raise HTTPException(
            status_code=409,
            detail="El plan está desactivado y no se puede asignar a una membresía.",
        )
    cambiar_periodo = (
        suscripcion_db.fecha_inicio != suscripcion.fecha_inicio
        or suscripcion_db.fecha_fin != suscripcion.fecha_fin
    )
    pagos_periodo_actual = []
    if cambiar_periodo and not cambiar_plan:
        pagos_periodo_actual = db.query(models.PagoModel).filter(
            models.PagoModel.suscripcion_id == suscripcion_db.id,
            models.PagoModel.plan_id == suscripcion_db.plan_id,
            models.PagoModel.periodo_inicio == suscripcion_db.fecha_inicio,
            models.PagoModel.periodo_fin == suscripcion_db.fecha_fin,
        ).all()
    for field, value in suscripcion.model_dump().items():
        setattr(suscripcion_db, field, value)
    for pago in pagos_periodo_actual:
        pago.periodo_inicio = suscripcion.fecha_inicio
        pago.periodo_fin = suscripcion.fecha_fin
    if cambiar_plan:
        suscripcion_db.precio_acordado = plan.precio
        suscripcion_db.duracion_acordada = plan.duracion_dias
    if cambiar_periodo:
        suscripcion_db.recargo_extemporaneo = 0
    suscripcion_db.estado = estado_actual(suscripcion_db.fecha_fin)
    db.commit()
    db.refresh(suscripcion_db)
    return respuestas_suscripciones(db, [suscripcion_db])[0]


@router.delete("/{suscripcion_id}", status_code=204)
def eliminar_suscripcion(suscripcion_id: int, db: Session = Depends(get_db)):
    suscripcion = db.get(models.SuscripcionModel, suscripcion_id)
    if not suscripcion:
        raise HTTPException(status_code=404, detail="La asignación de plan no existe.")

    tiene_movimientos = any((
        db.query(models.PagoModel.id).filter(
            models.PagoModel.suscripcion_id == suscripcion_id
        ).first(),
        db.query(models.SolicitudPagoModel.id).filter(
            models.SolicitudPagoModel.suscripcion_id == suscripcion_id
        ).first(),
        db.query(models.TransaccionWompiModel.id).filter(
            models.TransaccionWompiModel.suscripcion_id == suscripcion_id
        ).first(),
    ))
    if tiene_movimientos:
        raise HTTPException(
            status_code=409,
            detail=(
                "No se puede quitar esta asignación porque tiene pagos o solicitudes "
                "asociados. Conserva el historial financiero y corrige el plan asignado."
            ),
        )

    db.delete(suscripcion)
    db.commit()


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

    saldo_anterior = calcular_saldo_suscripcion(db, suscripcion, plan)
    habia_vencido = suscripcion.fecha_fin < date.today() and saldo_anterior["saldo_pendiente"] > 0
    suscripcion.fecha_inicio = max(date.today(), suscripcion.fecha_fin + timedelta(days=1))
    duracion = (
        suscripcion.duracion_acordada
        if suscripcion.duracion_acordada is not None
        else plan.duracion_dias
    )
    if suscripcion.corte_dia:
        suscripcion.fecha_fin = proxima_fecha_corte(
            suscripcion.fecha_inicio,
            suscripcion.corte_dia,
            inclusiva=False,
        )
    else:
        suscripcion.fecha_fin = suscripcion.fecha_inicio + timedelta(days=duracion)
    suscripcion.recargo_extemporaneo = RECARGO_EXTEMPORANEO if habia_vencido else Decimal("0")
    suscripcion.estado = estado_actual(suscripcion.fecha_fin)
    db.commit()
    db.refresh(suscripcion)
    return respuestas_suscripciones(db, [suscripcion])[0]


def proxima_fecha_corte(fecha: date, corte_dia: int, inclusiva: bool = True) -> date:
    if corte_dia not in {1, 15}:
        raise ValueError("El corte debe ser el día 1 o 15.")
    candidato = date(fecha.year, fecha.month, corte_dia)
    if candidato < fecha or (candidato == fecha and not inclusiva):
        mes = fecha.month + 1
        anio = fecha.year + (mes - 1) // 12
        mes = (mes - 1) % 12 + 1
        candidato = date(anio, mes, corte_dia)
    return candidato


def fecha_fin_inicial(fecha_inicio: date, duracion_dias: int, corte_dia: int) -> date:
    objetivo = fecha_inicio + timedelta(days=duracion_dias)
    return proxima_fecha_corte(objetivo, corte_dia)


@router.get("/", response_model=List[SuscripcionResponse])
def listar_suscripciones(db: Session = Depends(get_db)):
    sincronizar_suspension_por_mora(db)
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
