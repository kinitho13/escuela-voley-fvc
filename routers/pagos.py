from datetime import date
from decimal import Decimal
from html import escape
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, ConfigDict, Field, condecimal, field_validator
from fastapi.responses import HTMLResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

from database import get_db
from routers.auth import exigir_rol, get_current_user
import models

router = APIRouter(prefix="/pagos", tags=["Pagos"])


class PagoCreate(BaseModel):
    suscripcion_id: int
    monto: condecimal(max_digits=10, decimal_places=2, gt=0)  # type: ignore
    fecha_pago: date
    metodo_pago: str = Field(..., max_length=50)
    referencia: Optional[str] = Field(None, max_length=100)


class PagoResponse(PagoCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    plan_id: Optional[int]
    periodo_inicio: Optional[date]
    periodo_fin: Optional[date]


class PagoMasivoCreate(BaseModel):
    suscripcion_ids: List[int] = Field(..., min_length=1, max_length=100)
    fecha_pago: date
    metodo_pago: str = Field(..., min_length=1, max_length=50)
    referencia: Optional[str] = Field(None, max_length=100)

    @field_validator("suscripcion_ids")
    @classmethod
    def suscripciones_sin_repetir(cls, value):
        if len(set(value)) != len(value):
            raise ValueError("No repitas membresías en el pago masivo.")
        return value


def _saldo_pendiente_actual(db: Session, suscripcion, plan):
    precio = Decimal(str(plan.precio or 0))
    total_pagado = db.query(func.coalesce(func.sum(models.PagoModel.monto), 0)).filter(
        models.PagoModel.suscripcion_id == suscripcion.id,
        models.PagoModel.plan_id == suscripcion.plan_id,
        models.PagoModel.periodo_inicio == suscripcion.fecha_inicio,
        models.PagoModel.periodo_fin == suscripcion.fecha_fin,
    ).scalar()
    return precio, max(precio - Decimal(str(total_pagado or 0)), Decimal("0"))


@router.post(
    "/",
    response_model=PagoResponse,
    status_code=201,
    dependencies=[Depends(exigir_rol("administrador"))],
)
def registrar_pago(
    pago: PagoCreate,
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    suscripcion = db.query(models.SuscripcionModel).filter(models.SuscripcionModel.id == pago.suscripcion_id).first()
    if not suscripcion:
        raise HTTPException(status_code=404, detail="La suscripción especificada no existe.")

    plan = db.query(models.PlanModel).filter(models.PlanModel.id == suscripcion.plan_id).first()
    if not plan:
        raise HTTPException(status_code=409, detail="La suscripción tiene un plan inexistente.")

    precio, saldo_pendiente = _saldo_pendiente_actual(db, suscripcion, plan)
    if precio <= 0:
        raise HTTPException(status_code=409, detail="La membresía es de cortesía y no requiere pago.")

    if saldo_pendiente <= 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Esta membresía ya está pagada para el periodo actual.",
        )
    if pago.monto > saldo_pendiente:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"El pago supera el saldo pendiente de {saldo_pendiente}.",
        )

    nuevo_pago = models.PagoModel(
        **pago.model_dump(),
        plan_id=suscripcion.plan_id,
        periodo_inicio=suscripcion.fecha_inicio,
        periodo_fin=suscripcion.fecha_fin,
    )
    db.add(nuevo_pago)
    db.commit()
    db.refresh(nuevo_pago)
    return nuevo_pago


@router.post(
    "/masivo",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(exigir_rol("administrador"))],
)
def registrar_pagos_masivos(
    datos: PagoMasivoCreate,
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    resultados = []
    nuevos_pagos = []
    for suscripcion_id in datos.suscripcion_ids:
        suscripcion = db.query(models.SuscripcionModel).filter(
            models.SuscripcionModel.id == suscripcion_id
        ).first()
        if not suscripcion:
            resultados.append({
                "suscripcion_id": suscripcion_id,
                "estado": "omitido",
                "mensaje": "La membresía no existe.",
            })
            continue

        alumno = db.query(models.AlumnoModel).filter(
            models.AlumnoModel.id == suscripcion.alumno_id
        ).first()
        plan = db.query(models.PlanModel).filter(
            models.PlanModel.id == suscripcion.plan_id
        ).first()
        if not plan:
            mensaje = "La membresía tiene un plan inexistente."
        elif Decimal(str(plan.precio or 0)) <= 0:
            mensaje = "La membresía es de cortesía y no requiere pago."
        else:
            _, saldo_pendiente = _saldo_pendiente_actual(db, suscripcion, plan)
            if saldo_pendiente <= 0:
                mensaje = "La membresía ya está pagada para el periodo actual."
            else:
                pago = models.PagoModel(
                    suscripcion_id=suscripcion.id,
                    monto=saldo_pendiente,
                    fecha_pago=datos.fecha_pago,
                    metodo_pago=datos.metodo_pago,
                    referencia=datos.referencia,
                    plan_id=suscripcion.plan_id,
                    periodo_inicio=suscripcion.fecha_inicio,
                    periodo_fin=suscripcion.fecha_fin,
                )
                nuevos_pagos.append(pago)
                resultados.append({
                    "suscripcion_id": suscripcion.id,
                    "alumno": alumno.nombre_completo if alumno else "Sin nombre",
                    "estado": "registrado",
                    "monto": str(saldo_pendiente),
                })
                continue

        resultados.append({
            "suscripcion_id": suscripcion.id,
            "alumno": alumno.nombre_completo if alumno else "Sin nombre",
            "estado": "omitido",
            "mensaje": mensaje,
        })

    if nuevos_pagos:
        db.add_all(nuevos_pagos)
        db.commit()
    return {
        "registrados": len(nuevos_pagos),
        "omitidos": len(resultados) - len(nuevos_pagos),
        "resultados": resultados,
    }


@router.get("/", response_model=List[PagoResponse])
def listar_pagos(
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    return db.query(models.PagoModel).all()


@router.get("/{pago_id}/recibo", response_class=HTMLResponse)
def recibo_pago(
    pago_id: int,
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    pago = db.query(models.PagoModel).filter(models.PagoModel.id == pago_id).first()
    if not pago:
        raise HTTPException(status_code=404, detail="El pago no existe.")
    suscripcion = db.query(models.SuscripcionModel).filter(
        models.SuscripcionModel.id == pago.suscripcion_id
    ).first()
    alumno = db.query(models.AlumnoModel).filter(
        models.AlumnoModel.id == suscripcion.alumno_id
    ).first() if suscripcion else None
    plan = db.query(models.PlanModel).filter(
        models.PlanModel.id == (pago.plan_id or (suscripcion.plan_id if suscripcion else None))
    ).first()
    if not suscripcion or not alumno:
        raise HTTPException(status_code=409, detail="No se encontró el estudiante o membresía asociados al pago.")

    def texto(value):
        return escape(str(value or "—"), quote=True)

    def moneda(value):
        return f"${Decimal(str(value)):,.2f} COP".replace(",", "X").replace(".", ",").replace("X", ".")

    periodo = (
        f"{texto(pago.periodo_inicio)} al {texto(pago.periodo_fin)}"
        if pago.periodo_inicio and pago.periodo_fin else "No especificado"
    )
    return HTMLResponse(f"""<!doctype html>
<html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Recibo de pago #{pago.id}</title>
<style>
body{{font:16px Arial,sans-serif;color:#1e293b;margin:0;padding:32px;background:#f1f5f9}}
article{{max-width:680px;margin:auto;padding:36px;border:1px solid #cbd5e1;border-radius:16px;background:#fff}}
header{{display:flex;align-items:center;gap:16px;border-bottom:2px solid #0f766e;padding-bottom:20px}}
header img{{width:72px;height:72px;object-fit:cover;border-radius:12px}}
h1{{font-size:24px;margin:0}}.muted{{color:#64748b;font-size:14px}}
dl{{display:grid;grid-template-columns:1fr 1fr;gap:18px;margin:28px 0}}
dt{{font-size:12px;text-transform:uppercase;color:#64748b}}dd{{margin:5px 0 0;font-weight:600}}
.total{{font-size:24px;color:#0f766e}}button{{padding:12px 18px;background:#0f766e;color:#fff;border:0;border-radius:8px;cursor:pointer}}
@media print{{body{{padding:0;background:#fff}}article{{border:0;box-shadow:none}}button{{display:none}}}}
</style><body><article>
<header><img src="/static/logo.png" alt="Logo de la escuela"><div><h1>Escuela de Vóley</h1><p class="muted">Comprobante de pago</p></div></header>
<dl>
<div><dt>Recibo</dt><dd>#{pago.id}</dd></div>
<div><dt>Fecha de pago</dt><dd>{texto(pago.fecha_pago)}</dd></div>
<div><dt>Estudiante</dt><dd>{texto(alumno.nombre_completo)}</dd></div>
<div><dt>Documento</dt><dd>{texto(alumno.documento)}</dd></div>
<div><dt>Plan</dt><dd>{texto(plan.nombre if plan else "Plan histórico")}</dd></div>
<div><dt>Periodo pagado</dt><dd>{periodo}</dd></div>
<div><dt>Método de pago</dt><dd>{texto(pago.metodo_pago)}</dd></div>
<div><dt>Referencia</dt><dd>{texto(pago.referencia)}</dd></div>
</dl><p class="total">{moneda(pago.monto)}</p>
<p class="muted">Conserve este comprobante como constancia del pago registrado.</p>
<button type="button" onclick="window.print()">Imprimir o guardar como PDF</button>
</article></body></html>""")


@router.delete(
    "/{pago_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(exigir_rol("administrador"))],
)
def eliminar_pago(
    pago_id: int,
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    pago = db.query(models.PagoModel).filter(models.PagoModel.id == pago_id).first()
    if not pago:
        raise HTTPException(status_code=404, detail="El pago no existe.")

    db.delete(pago)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
