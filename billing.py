from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func
from sqlalchemy.orm import Session

import models


RECARGO_EXTEMPORANEO = Decimal("10000.00")


def calcular_saldo_suscripcion(db: Session, suscripcion, plan, hoy: date | None = None) -> dict:
    hoy = hoy or date.today()
    precio = Decimal(str(
        suscripcion.precio_acordado
        if suscripcion.precio_acordado is not None
        else plan.precio or 0
    ))
    total_pagado = Decimal(str(db.query(
        func.coalesce(func.sum(models.PagoModel.monto), 0)
    ).filter(
        models.PagoModel.suscripcion_id == suscripcion.id,
        models.PagoModel.plan_id == suscripcion.plan_id,
        models.PagoModel.periodo_inicio == suscripcion.fecha_inicio,
        models.PagoModel.periodo_fin == suscripcion.fecha_fin,
    ).scalar() or 0))

    recargo = Decimal(str(getattr(suscripcion, "recargo_extemporaneo", 0) or 0))
    if precio > 0 and suscripcion.fecha_fin < hoy and total_pagado < precio:
        recargo = max(recargo, RECARGO_EXTEMPORANEO)

    total_debido = precio + recargo
    return {
        "precio": precio,
        "total_pagado": total_pagado,
        "recargo_extemporaneo": recargo,
        "total_debido": total_debido,
        "saldo_pendiente": max(total_debido - total_pagado, Decimal("0")),
    }


def sincronizar_suspension_por_mora(
    db: Session,
    usuarios: list[models.UsuarioModel] | None = None,
    hoy: date | None = None,
) -> list[models.UsuarioModel]:
    hoy = hoy or date.today()
    if usuarios is None:
        usuarios = db.query(models.UsuarioModel).filter(
            models.UsuarioModel.rol == "alumno"
        ).all()
    else:
        usuarios = [usuario for usuario in usuarios if usuario.rol == "alumno"]
    if not usuarios:
        return []

    usuario_ids = [usuario.id for usuario in usuarios]
    relaciones = db.query(
        models.UsuarioAlumnoModel.usuario_id,
        models.UsuarioAlumnoModel.alumno_id,
    ).filter(models.UsuarioAlumnoModel.usuario_id.in_(usuario_ids)).all()
    alumnos_por_usuario: dict[int, set[int]] = {usuario.id: set() for usuario in usuarios}
    usuarios_por_alumno: dict[int, set[int]] = {}
    for usuario_id, alumno_id in relaciones:
        alumnos_por_usuario[usuario_id].add(alumno_id)
        usuarios_por_alumno.setdefault(alumno_id, set()).add(usuario_id)

    todos_los_alumnos = set(usuarios_por_alumno)
    alumnos_en_mora: set[int] = set()
    if todos_los_alumnos:
        limite_mora = hoy - timedelta(days=15)
        suscripciones = db.query(models.SuscripcionModel).filter(
            models.SuscripcionModel.alumno_id.in_(todos_los_alumnos),
            models.SuscripcionModel.fecha_fin <= limite_mora,
        ).all()
        planes = {
            plan.id: plan
            for plan in db.query(models.PlanModel).filter(
                models.PlanModel.id.in_({suscripcion.plan_id for suscripcion in suscripciones})
            ).all()
        } if suscripciones else {}
        for suscripcion in suscripciones:
            plan = planes.get(suscripcion.plan_id)
            if plan is None:
                raise RuntimeError(
                    f"La membresía {suscripcion.id} tiene un plan inexistente."
                )
            if calcular_saldo_suscripcion(db, suscripcion, plan, hoy)["saldo_pendiente"] > 0:
                alumnos_en_mora.add(suscripcion.alumno_id)

    usuarios_actualizados = []
    for usuario in usuarios:
        tiene_mora = any(
            alumno_id in alumnos_en_mora
            for alumno_id in alumnos_por_usuario[usuario.id]
        )
        if tiene_mora and usuario.activo:
            usuario.activo = False
            usuario.desactivado_por_mora = True
            usuario.token_version += 1
            usuarios_actualizados.append(usuario)
        elif not tiene_mora and usuario.desactivado_por_mora:
            usuario.activo = True
            usuario.desactivado_por_mora = False
            usuario.token_version += 1
            usuarios_actualizados.append(usuario)

    if usuarios_actualizados:
        db.commit()
    return usuarios_actualizados
