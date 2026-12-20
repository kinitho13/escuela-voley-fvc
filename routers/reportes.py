from io import BytesIO
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from sqlalchemy.orm import Session
from sqlalchemy import func
from database import get_db
import models
from routers.auth import exigir_roles
from routers.suscripciones import actualizar_estados_vencidos, respuestas_suscripciones

router = APIRouter(
    prefix="/reportes",
    tags=["Reportes y Analíticas"],
    dependencies=[Depends(exigir_roles("administrador", "colaborador"))]
)

@router.get("/financiero")
def reporte_financiero(db: Session = Depends(get_db)):
    """Calcula los ingresos totales y la cantidad de pagos registrados en FVC."""
    total_ingresos = db.query(func.sum(models.PagoModel.monto)).scalar() or 0.0
    total_pagos = db.query(models.PagoModel).count()

    return {
        "sistema": "FVC Volleyball Club Noeud Sportif",
        "total_ingresos": float(total_ingresos),
        "cantidad_pagos_registrados": total_pagos
    }

@router.get("/financiero/resumen")
def reporte_financiero_legacy(db: Session = Depends(get_db)):
    resumen = reporte_financiero(db)
    return {
        "total_recaudado": resumen["total_ingresos"],
        "cantidad_pagos_registrados": resumen["cantidad_pagos_registrados"]
    }

@router.get("/suscripciones-estado")
def reporte_suscripciones(db: Session = Depends(get_db)):
    """Muestra el total de suscripciones registradas en el sistema."""
    suscripciones = actualizar_estados_vencidos(db)
    total_suscripciones = len(suscripciones)
    activas = sum(suscripcion.estado == "Activa" for suscripcion in suscripciones)

    return {
        "sistema": "FVC Volleyball Club Noeud Sportif",
        "total_suscripciones": total_suscripciones,
        "suscripciones_activas": activas,
        "suscripciones_inactivas_o_vencidas": total_suscripciones - activas
    }


@router.get("/exportar-excel")
def exportar_reportes_excel(
    alumno_id: int | None = Query(None, gt=0),
    db: Session = Depends(get_db),
):
    consulta_alumnos = db.query(models.AlumnoModel)
    if alumno_id is not None:
        consulta_alumnos = consulta_alumnos.filter(models.AlumnoModel.id == alumno_id)
    alumnos = consulta_alumnos.order_by(models.AlumnoModel.nombre_completo).all()
    if alumno_id is not None and not alumnos:
        raise HTTPException(status_code=404, detail="El deportista no existe.")
    planes = {plan.id: plan.nombre for plan in db.query(models.PlanModel).all()}
    alumnos_por_id = {alumno.id: alumno for alumno in alumnos}
    suscripciones = actualizar_estados_vencidos(db)
    if alumno_id is not None:
        suscripciones = [
            suscripcion for suscripcion in suscripciones
            if suscripcion.alumno_id == alumno_id
        ]
    suscripciones_por_id = {suscripcion.id: suscripcion for suscripcion in suscripciones}
    estados_suscripcion = {
        suscripcion.id: suscripcion
        for suscripcion in respuestas_suscripciones(db, suscripciones)
    }

    workbook = Workbook()
    estudiantes = workbook.active
    estudiantes.title = "Deportistas"
    estudiantes.append([
        "ID", "Documento", "Nombre completo", "Categoría", "Fecha nacimiento",
        "Teléfono", "Acudiente", "Teléfono acudiente", "Fecha ingreso", "Activo",
    ])
    for alumno in alumnos:
        estudiantes.append([
            alumno.id, alumno.documento, alumno.nombre_completo, alumno.categoria,
            alumno.fecha_nacimiento, alumno.telefono, alumno.nombre_acudiente,
            alumno.telefono_acudiente, alumno.fecha_ingreso, alumno.activo,
        ])

    membresias = workbook.create_sheet("Membresías")
    membresias.append([
        "ID", "Deportista", "Documento", "Plan", "Desde", "Válida hasta",
        "Vigencia", "Estado de pago", "Total pagado", "Saldo pendiente",
    ])
    for suscripcion in suscripciones:
        estado = estados_suscripcion[suscripcion.id]
        alumno = alumnos_por_id.get(suscripcion.alumno_id)
        membresias.append([
            suscripcion.id,
            alumno.nombre_completo if alumno else "Deportista eliminado",
            alumno.documento if alumno else "",
            planes.get(suscripcion.plan_id, "Plan histórico"),
            suscripcion.fecha_inicio,
            suscripcion.fecha_fin,
            estado.estado,
            estado.estado_pago,
            float(estado.total_pagado),
            float(estado.saldo_pendiente),
        ])

    pagos = workbook.create_sheet("Pagos")
    pagos.append([
        "ID", "Fecha", "Deportista", "Documento", "Plan", "Periodo desde",
        "Periodo hasta", "Monto", "Método", "Referencia",
    ])
    consulta_pagos = db.query(models.PagoModel)
    if alumno_id is not None:
        consulta_pagos = consulta_pagos.filter(
            models.PagoModel.suscripcion_id.in_(suscripciones_por_id)
        )
    registros_pago = consulta_pagos.order_by(
        models.PagoModel.fecha_pago.desc(), models.PagoModel.id.desc()
    ).all()
    for pago in registros_pago:
        suscripcion = suscripciones_por_id.get(pago.suscripcion_id)
        alumno = alumnos_por_id.get(suscripcion.alumno_id) if suscripcion else None
        pagos.append([
            pago.id, pago.fecha_pago,
            alumno.nombre_completo if alumno else "Deportista eliminado",
            alumno.documento if alumno else "",
            planes.get(pago.plan_id, planes.get(suscripcion.plan_id, "Plan histórico") if suscripcion else "Plan histórico"),
            pago.periodo_inicio, pago.periodo_fin, float(Decimal(str(pago.monto))),
            pago.metodo_pago, pago.referencia,
        ])

    movimientos = workbook.create_sheet("Ingresos y gastos")
    movimientos.append(["Fecha", "Tipo", "Clasificación", "Concepto", "Valor", "Referencia"])
    consulta_movimientos = db.query(models.MovimientoFinancieroModel)
    if alumno_id is not None:
        pago_ids = [pago.id for pago in registros_pago]
        kit_solicitud_ids = [
            solicitud.id
            for solicitud in db.query(models.SolicitudKitModel).filter(
                models.SolicitudKitModel.alumno_id == alumno_id
            ).all()
        ]
        consulta_movimientos = consulta_movimientos.filter(
            (models.MovimientoFinancieroModel.pago_id.in_(pago_ids) if pago_ids else False)
            | (
                models.MovimientoFinancieroModel.solicitud_kit_id.in_(kit_solicitud_ids)
                if kit_solicitud_ids else False
            )
        )
    for movimiento in consulta_movimientos.order_by(
        models.MovimientoFinancieroModel.fecha,
        models.MovimientoFinancieroModel.id,
    ).all():
        movimientos.append([
            movimiento.fecha,
            movimiento.tipo,
            movimiento.categoria,
            movimiento.concepto,
            float(movimiento.monto),
            movimiento.referencia,
        ])

    for worksheet in workbook.worksheets:
        worksheet.freeze_panes = "A2"
        worksheet.auto_filter.ref = worksheet.dimensions
        for cell in worksheet[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="0F766E")
        for column in worksheet.columns:
            values = [len(str(cell.value or "")) for cell in column]
            worksheet.column_dimensions[column[0].column_letter].width = min(max(max(values, default=10) + 2, 12), 36)

    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    filename = (
        f"reporte_deportista_{alumno_id}_{date.today().isoformat()}.xlsx"
        if alumno_id is not None
        else f"reporte_voley_{date.today().isoformat()}.xlsx"
    )
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

@router.get("/asistencias-resumen")
def reporte_asistencias(db: Session = Depends(get_db)):
    """Obtiene un resumen global de las asistencias registradas."""
    total_registros = db.query(models.AsistenciaModel).count()
    presentes = db.query(models.AsistenciaModel).filter(models.AsistenciaModel.presente == True).count()

    porcentaje = (presentes / total_registros * 100) if total_registros > 0 else 0.0

    return {
        "sistema": "FVC Volleyball Club Noeud Sportif",
        "total_registros_asistencia": total_registros,
        "asistencias_presente": presentes,
        "porcentaje_asistencia": round(porcentaje, 2)
    }

@router.get("/asistencias/stats")
def reporte_asistencias_legacy(db: Session = Depends(get_db)):
    resumen = reporte_asistencias(db)
    return {
        "total_asistencias_presente": resumen["asistencias_presente"],
        "total_control_asistencias": resumen["total_registros_asistencia"],
        "porcentaje_asistencia": resumen["porcentaje_asistencia"]
    }
