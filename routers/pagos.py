import hashlib
import hmac
import logging
import os
from datetime import date, datetime, timezone
from decimal import Decimal
from html import escape
from pathlib import Path
from typing import List, Literal, Optional
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Response, UploadFile, status
from pydantic import BaseModel, ConfigDict, Field, condecimal, field_validator
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from billing import calcular_saldo_suscripcion
from database import get_db
from email_service import EmailError, enviar_correo
from routers.auth import alumnos_vinculados, exigir_rol, exigir_roles, get_current_user
import models

router = APIRouter(
    prefix="/pagos",
    tags=["Pagos"],
    dependencies=[Depends(exigir_roles("administrador", "colaborador"))],
)
portal_router = APIRouter(prefix="/portal", tags=["Pagos de acudientes y deportistas"])
webhook_router = APIRouter(prefix="/webhooks", tags=["Webhooks de pagos"])
MAX_COMPROBANTE_SIZE = 5 * 1024 * 1024
logger = logging.getLogger(__name__)


class PagoCreate(BaseModel):
    suscripcion_id: int
    monto: condecimal(max_digits=10, decimal_places=2, gt=0)  # type: ignore
    fecha_pago: date
    metodo_pago: Literal["NEQUI", "DAVIPLATA"]
    referencia: Optional[str] = Field(None, max_length=100)


class PagoResponse(PagoCreate):
    model_config = ConfigDict(from_attributes=True)

    metodo_pago: str
    id: int
    plan_id: Optional[int]
    periodo_inicio: Optional[date]
    periodo_fin: Optional[date]


class PagoMasivoCreate(BaseModel):
    suscripcion_ids: List[int] = Field(..., min_length=1, max_length=100)
    fecha_pago: date
    metodo_pago: Literal["NEQUI", "DAVIPLATA"]
    referencia: Optional[str] = Field(None, max_length=100)

    @field_validator("suscripcion_ids")
    @classmethod
    def suscripciones_sin_repetir(cls, value):
        if len(set(value)) != len(value):
            raise ValueError("No repitas membresías en el pago masivo.")
        return value


class ConfiguracionPagoUpdate(BaseModel):
    banco: str = Field(..., max_length=80)
    tipo_cuenta: str = Field(..., max_length=40)
    numero_cuenta: str = Field(..., max_length=50)
    titular: str = Field(..., max_length=120)
    documento_titular: Optional[str] = Field(None, max_length=30)
    instrucciones: Optional[str] = Field(None, max_length=1000)
    enlace_wompi: Optional[str] = Field(None, max_length=255)
    numero_pago: str = Field("3143449998", min_length=10, max_length=10, pattern=r"^3\d{9}$")
    activo: bool

    @field_validator("banco", "tipo_cuenta", "numero_cuenta", "titular")
    @classmethod
    def campos_requeridos_sin_espacios(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("Este campo es obligatorio.")
        return value

    @field_validator("documento_titular", "instrucciones")
    @classmethod
    def normalizar_opcionales(cls, value):
        return value.strip() or None if value is not None else None

    @field_validator("enlace_wompi")
    @classmethod
    def validar_enlace_wompi(cls, value):
        if value is None or not value.strip():
            return None
        value = value.strip()
        enlace = urlsplit(value)
        if enlace.scheme != "https" or enlace.hostname != "checkout.wompi.co" or not enlace.path.startswith("/l/"):
            raise ValueError("Ingresa un enlace de pago Wompi válido.")
        return value


class ConfiguracionPagoResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    banco: str
    tipo_cuenta: str
    numero_cuenta: str
    titular: str
    documento_titular: Optional[str]
    instrucciones: Optional[str]
    enlace_wompi: Optional[str] = None
    activo: bool
    wompi_activo: bool = False
    wompi_entorno: Optional[str] = None
    numero_pago: str = "3143449998"
    medios_electronicos: list[str] = Field(default_factory=lambda: ["NEQUI", "DAVIPLATA"])


class NumeroPagoUpdate(BaseModel):
    numero_pago: str = Field(..., min_length=10, max_length=10, pattern=r"^3\d{9}$")


class SolicitudPagoResponse(BaseModel):
    id: int
    suscripcion_id: int
    alumno_id: int
    alumno: str
    plan: str
    usuario: str
    monto: Decimal
    medio_pago: str
    referencia: Optional[str]
    estado: str
    observacion_admin: Optional[str]
    creado_en: str


class RechazarSolicitudPago(BaseModel):
    observacion: str = Field(..., min_length=1, max_length=255)

    @field_validator("observacion")
    @classmethod
    def observacion_no_vacia(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("Escribe el motivo del rechazo.")
        return value


class SolicitudPagoPropiaResponse(BaseModel):
    id: int
    suscripcion_id: int
    alumno_id: int
    plan: str
    monto: Decimal
    medio_pago: str
    estado: str
    observacion_admin: Optional[str]
    creado_en: str
    revisado_en: Optional[str]
    tiene_comprobante: bool


class WompiTransactionResponse(BaseModel):
    id: int
    suscripcion_id: int
    alumno_id: int
    referencia: str
    monto: Decimal
    estado: str
    creado_en: str
    pago_id: Optional[int]


def _configuracion_pago(db: Session) -> dict:
    wompi = _wompi_settings()
    configuracion = db.get(models.ConfiguracionPagoModel, 1)
    if not configuracion:
        return {
            "banco": "",
            "tipo_cuenta": "",
            "numero_cuenta": "",
            "titular": "",
            "documento_titular": None,
            "instrucciones": None,
            "activo": False,
            "enlace_wompi": "https://checkout.wompi.co/l/VPOS_iDA50u",
            "numero_pago": "3143449998",
            "wompi_activo": wompi["activo"],
            "wompi_entorno": wompi["entorno"],
        }
    return {
        **ConfiguracionPagoResponse.model_validate(configuracion).model_dump(),
        "wompi_activo": wompi["activo"],
        "wompi_entorno": wompi["entorno"],
    }


def _wompi_settings() -> dict:
    public_key = os.getenv("WOMPI_PUBLIC_KEY", "").strip()
    integrity_secret = os.getenv("WOMPI_INTEGRITY_SECRET", "").strip()
    events_secret = os.getenv("WOMPI_EVENTS_SECRET", "").strip()
    environment = "test" if public_key.startswith("pub_test_") else "prod" if public_key.startswith("pub_prod_") else None
    return {
        "activo": bool(public_key and integrity_secret and events_secret and environment),
        "public_key": public_key,
        "integrity_secret": integrity_secret,
        "events_secret": events_secret,
        "entorno": environment,
    }


def _notificar_pago_aprobado(usuario: Optional[models.UsuarioModel], pago: models.PagoModel) -> bool:
    correo_administrador = os.getenv("PAYMENT_ALERT_EMAIL", "").strip()
    if not correo_administrador:
        logger.error("Falta PAYMENT_ALERT_EMAIL; no se notificó el pago %s.", pago.id)
        return False
    if not usuario or not usuario.email:
        logger.error("No se encontró el correo del usuario para notificar el pago %s.", pago.id)
        return False

    asunto = "Pago aprobado - FVC Volleyball Club Noeud Sportif"
    cuerpo = (
        "Se aprobó un pago en el sistema de FVC Volleyball Club Noeud Sportif.\n\n"
        f"Monto: COP {pago.monto}\n"
        f"Método: {pago.metodo_pago}\n"
        f"Referencia: {pago.referencia or 'No disponible'}\n"
        f"Registro de pago: {pago.id}\n"
    )
    destinatarios = [
        ("alumno/acudiente", usuario.email),
        ("administrador", correo_administrador),
    ]
    enviados = True
    direcciones_enviadas = set()
    for tipo_destinatario, direccion in destinatarios:
        if direccion in direcciones_enviadas:
            continue
        direcciones_enviadas.add(direccion)
        try:
            enviar_correo(direccion, asunto, cuerpo)
        except EmailError:
            logger.exception(
                "No se pudo enviar la alerta de pago %s al destinatario tipo %s.",
                pago.id,
                tipo_destinatario,
            )
            enviados = False
    return enviados


def _valor_propiedad(datos: dict, ruta: str):
    valor = datos
    for componente in ruta.split("."):
        if not isinstance(valor, dict) or componente not in valor:
            raise ValueError(f"Falta la propiedad firmada {ruta}.")
        valor = valor[componente]
    if valor is None:
        raise ValueError(f"La propiedad firmada {ruta} es nula.")
    return str(valor)


def _tipo_comprobante(contents: bytes) -> Optional[str]:
    if contents.startswith(b"%PDF-"):
        return "application/pdf"
    if contents.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if contents.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    return None


@router.get("/configuracion", response_model=ConfiguracionPagoResponse)
def obtener_configuracion_pago(db: Session = Depends(get_db)):
    return _configuracion_pago(db)


@router.put(
    "/configuracion",
    response_model=ConfiguracionPagoResponse,
    dependencies=[Depends(exigir_rol("administrador"))],
)
def guardar_configuracion_pago(
    datos: ConfiguracionPagoUpdate,
    db: Session = Depends(get_db),
):
    configuracion = db.get(models.ConfiguracionPagoModel, 1)
    if configuracion is None:
        configuracion = models.ConfiguracionPagoModel(id=1)
        db.add(configuracion)
    for campo, valor in datos.model_dump().items():
        setattr(configuracion, campo, valor)
    db.commit()
    db.refresh(configuracion)
    return _configuracion_pago(db)


@router.put(
    "/configuracion/numero",
    response_model=ConfiguracionPagoResponse,
    dependencies=[Depends(exigir_rol("administrador"))],
)
def guardar_numero_pago(
    datos: NumeroPagoUpdate,
    db: Session = Depends(get_db),
):
    configuracion = db.get(models.ConfiguracionPagoModel, 1)
    if configuracion is None:
        configuracion = models.ConfiguracionPagoModel(id=1)
        db.add(configuracion)
    configuracion.numero_pago = datos.numero_pago
    db.commit()
    db.refresh(configuracion)
    return _configuracion_pago(db)


@portal_router.get("/configuracion-pago", response_model=ConfiguracionPagoResponse)
def configuracion_pago_portal(
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    if current_user.rol not in {"alumno", "acudiente"}:
        raise HTTPException(status_code=403, detail="Esta configuración es solo para deportistas y acudientes.")
    return _configuracion_pago(db)


@portal_router.post("/wompi/checkout")
def crear_checkout_wompi(
    current_user: models.UsuarioModel = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.rol not in {"alumno", "acudiente"}:
        raise HTTPException(status_code=403, detail="Solo deportistas y acudientes pueden pagar.")
    raise HTTPException(
        status_code=status.HTTP_410_GONE,
        detail=(
            "El único medio de pago disponible es NEQUI o DAVIPLATA al "
            f"{_configuracion_pago(db)['numero_pago']}."
        ),
    )


@portal_router.get("/mis-transacciones-wompi", response_model=list[WompiTransactionResponse])
def mis_transacciones_wompi(
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    if current_user.rol not in {"alumno", "acudiente"}:
        raise HTTPException(status_code=403, detail="Este historial es solo para deportistas y acudientes.")
    vinculados = alumnos_vinculados(db, current_user) or []
    transacciones = db.query(models.TransaccionWompiModel).join(
        models.SuscripcionModel,
        models.TransaccionWompiModel.suscripcion_id == models.SuscripcionModel.id,
    ).filter(
        models.SuscripcionModel.alumno_id.in_(vinculados),
    ).order_by(models.TransaccionWompiModel.creado_en.desc()).all()
    return [
        WompiTransactionResponse(
            id=transaccion.id,
            suscripcion_id=transaccion.suscripcion_id,
            alumno_id=db.get(models.SuscripcionModel, transaccion.suscripcion_id).alumno_id,
            referencia=transaccion.referencia,
            monto=transaccion.monto,
            estado=transaccion.estado,
            creado_en=transaccion.creado_en.isoformat(),
            pago_id=transaccion.pago_id,
        )
        for transaccion in transacciones
    ]


@webhook_router.post("/wompi")
async def recibir_evento_wompi(
    request: Request,
    db: Session = Depends(get_db),
):
    wompi = _wompi_settings()
    if not wompi["events_secret"]:
        raise HTTPException(status_code=503, detail="La recepción de eventos de Wompi no está configurada.")
    try:
        evento = await request.json()
    except ValueError as error:
        raise HTTPException(status_code=400, detail="El evento de Wompi no contiene JSON válido.") from error

    if not isinstance(evento, dict) or evento.get("event") != "transaction.updated":
        return {"recibido": True}
    data = evento.get("data")
    firma_evento = evento.get("signature")
    if not isinstance(data, dict) or not isinstance(firma_evento, dict):
        raise HTTPException(status_code=400, detail="El evento de Wompi está incompleto.")
    propiedades = firma_evento.get("properties")
    marca_tiempo = evento.get("timestamp")
    checksum = request.headers.get("x-event-checksum") or firma_evento.get("checksum")
    if (
        not isinstance(propiedades, list)
        or not propiedades
        or not all(isinstance(propiedad, str) for propiedad in propiedades)
        or marca_tiempo is None
        or not isinstance(checksum, str)
        or not checksum
    ):
        raise HTTPException(status_code=400, detail="Faltan datos de firma en el evento de Wompi.")
    try:
        cadena_firmada = "".join(_valor_propiedad(data, propiedad) for propiedad in propiedades)
        cadena_firmada += str(marca_tiempo) + wompi["events_secret"]
    except (TypeError, ValueError) as error:
        raise HTTPException(status_code=400, detail="No se pudo validar la firma del evento de Wompi.") from error
    checksum_calculado = hashlib.sha256(cadena_firmada.encode("utf-8")).hexdigest()
    if not hmac.compare_digest(checksum_calculado.lower(), str(checksum).lower()):
        raise HTTPException(status_code=401, detail="La firma del evento de Wompi no es válida.")

    transaccion_evento = data.get("transaction")
    if not isinstance(transaccion_evento, dict):
        raise HTTPException(status_code=400, detail="El evento no contiene los datos de la transacción.")
    if evento.get("environment") != wompi["entorno"]:
        raise HTTPException(status_code=400, detail="El ambiente del evento no coincide con la configuración.")
    referencia = transaccion_evento.get("reference")
    if not referencia:
        return {"recibido": True}

    transaccion = db.query(models.TransaccionWompiModel).filter(
        models.TransaccionWompiModel.referencia == str(referencia)
    ).with_for_update().first()
    if not transaccion or transaccion.pago_id is not None:
        return {"recibido": True}
    estado = str(transaccion_evento.get("status", ""))
    id_transaccion = transaccion_evento.get("id")
    transaccion_duplicada = db.query(models.TransaccionWompiModel).filter(
        models.TransaccionWompiModel.wompi_transaction_id == str(id_transaccion),
        models.TransaccionWompiModel.id != transaccion.id,
    ).first() if id_transaccion else None
    if transaccion_duplicada:
        transaccion.estado = "REVISION_REQUERIDA"
        db.commit()
        return {"recibido": True}
    if estado in {"PENDING", "IN_PROCESS", "CREATED"}:
        transaccion.estado = "PENDIENTE"
        transaccion.wompi_transaction_id = str(id_transaccion) if id_transaccion else None
        db.commit()
        return {"recibido": True}
    if estado != "APPROVED":
        transaccion.estado = estado or "ERROR"
        transaccion.wompi_transaction_id = str(id_transaccion) if id_transaccion else None
        db.commit()
        return {"recibido": True}

    monto_evento = transaccion_evento.get("amount_in_cents")
    if (
        transaccion_evento.get("currency") != "COP"
        or not isinstance(monto_evento, int)
        or monto_evento != int(transaccion.monto * 100)
        or not id_transaccion
    ):
        transaccion.estado = "REVISION_REQUERIDA"
        transaccion.wompi_transaction_id = str(id_transaccion) if id_transaccion else None
        db.commit()
        return {"recibido": True}

    suscripcion = db.query(models.SuscripcionModel).filter(
        models.SuscripcionModel.id == transaccion.suscripcion_id
    ).with_for_update().first()
    plan = db.get(models.PlanModel, suscripcion.plan_id) if suscripcion else None
    if not suscripcion or not plan:
        transaccion.estado = "REVISION_REQUERIDA"
        transaccion.wompi_transaction_id = str(id_transaccion)
        db.commit()
        return {"recibido": True}
    saldo_actual = calcular_saldo_suscripcion(db, suscripcion, plan)
    saldo_pendiente = saldo_actual["saldo_pendiente"]
    if transaccion.monto > saldo_pendiente or (
        (suscripcion.fecha_fin < date.today() or saldo_actual["recargo_extemporaneo"] > 0)
        and transaccion.monto != saldo_pendiente
    ):
        transaccion.estado = "REVISION_REQUERIDA"
        transaccion.wompi_transaction_id = str(id_transaccion)
        db.commit()
        return {"recibido": True}

    pago = models.PagoModel(
        suscripcion_id=suscripcion.id,
        monto=transaccion.monto,
        fecha_pago=date.today(),
        metodo_pago="Wompi",
        referencia=str(id_transaccion),
        plan_id=suscripcion.plan_id,
        periodo_inicio=suscripcion.fecha_inicio,
        periodo_fin=suscripcion.fecha_fin,
    )
    db.add(pago)
    db.flush()
    from routers.finanzas import registrar_ingreso_pago
    registrar_ingreso_pago(db, pago)
    transaccion.estado = "APPROVED"
    transaccion.wompi_transaction_id = str(id_transaccion)
    transaccion.pago_id = pago.id
    db.commit()
    usuario = db.get(models.UsuarioModel, transaccion.usuario_id)
    correo_notificado = _notificar_pago_aprobado(usuario, pago)
    return {
        "recibido": True,
        "pago_id": pago.id,
        "correo_notificado": correo_notificado,
    }

@portal_router.post("/solicitudes-pago", status_code=status.HTTP_201_CREATED)
async def crear_solicitud_pago(
    suscripcion_id: int = Form(...),
    monto: Decimal = Form(...),
    medio_pago: Literal["NEQUI", "DAVIPLATA"] = Form(...),
    referencia: Optional[str] = Form(None, max_length=100),
    comprobante: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    if current_user.rol not in {"alumno", "acudiente"}:
        raise HTTPException(status_code=403, detail="Solo deportistas y acudientes pueden enviar comprobantes.")
    if monto <= 0:
        raise HTTPException(status_code=422, detail="El monto debe ser mayor que cero.")
    vinculados = alumnos_vinculados(db, current_user) or []
    suscripcion = db.query(models.SuscripcionModel).filter(
        models.SuscripcionModel.id == suscripcion_id,
        models.SuscripcionModel.alumno_id.in_(vinculados),
    ).first()
    if not suscripcion:
        raise HTTPException(status_code=404, detail="No se encontró una membresía vinculada a tu cuenta.")

    plan = db.query(models.PlanModel).filter(models.PlanModel.id == suscripcion.plan_id).first()
    if not plan:
        raise HTTPException(status_code=409, detail="La membresía tiene un plan inexistente.")
    saldo_actual = calcular_saldo_suscripcion(db, suscripcion, plan)
    saldo_pendiente = saldo_actual["saldo_pendiente"]
    if saldo_pendiente <= 0:
        raise HTTPException(status_code=409, detail="Esta membresía no tiene saldo pendiente.")
    if (
        (suscripcion.fecha_fin < date.today() or saldo_actual["recargo_extemporaneo"] > 0)
        and monto != saldo_pendiente
    ):
        raise HTTPException(
            status_code=409,
            detail=f"El pago extemporáneo debe cubrir el saldo completo de {saldo_pendiente}, incluido el recargo de $10.000.",
        )
    if monto > saldo_pendiente:
        raise HTTPException(
            status_code=400,
            detail=f"El monto supera el saldo pendiente de {saldo_pendiente}.",
        )

    contenido = await comprobante.read(MAX_COMPROBANTE_SIZE + 1)
    await comprobante.close()
    if len(contenido) > MAX_COMPROBANTE_SIZE:
        raise HTTPException(status_code=413, detail="El comprobante supera el límite de 5 MB.")
    tipo_archivo = _tipo_comprobante(contenido)
    if not tipo_archivo:
        raise HTTPException(status_code=400, detail="Adjunta un comprobante PDF, PNG o JPEG válido.")

    solicitud = models.SolicitudPagoModel(
        usuario_id=current_user.id,
        suscripcion_id=suscripcion.id,
        monto=monto,
        medio_pago=medio_pago,
        referencia=referencia.strip() if referencia and referencia.strip() else None,
        nombre_archivo=Path(comprobante.filename or "comprobante").name[:120],
        tipo_archivo=tipo_archivo,
        comprobante=contenido,
    )
    db.add(solicitud)
    db.commit()
    db.refresh(solicitud)
    return {
        "id": solicitud.id,
        "suscripcion_id": solicitud.suscripcion_id,
        "monto": solicitud.monto,
        "estado": solicitud.estado,
        "mensaje": "Comprobante enviado. El saldo se actualizará cuando administración lo apruebe.",
    }


@portal_router.get("/mis-solicitudes-pago", response_model=list[SolicitudPagoPropiaResponse])
def mis_solicitudes_pago(
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    if current_user.rol not in {"alumno", "acudiente"}:
        raise HTTPException(status_code=403, detail="Este historial es solo para deportistas y acudientes.")
    vinculados = alumnos_vinculados(db, current_user) or []
    solicitudes = db.query(models.SolicitudPagoModel).join(
        models.SuscripcionModel,
        models.SolicitudPagoModel.suscripcion_id == models.SuscripcionModel.id,
    ).filter(
        models.SuscripcionModel.alumno_id.in_(vinculados)
    ).order_by(models.SolicitudPagoModel.creado_en.desc()).all()
    salida = []
    for solicitud in solicitudes:
        suscripcion = db.get(models.SuscripcionModel, solicitud.suscripcion_id)
        plan = db.get(models.PlanModel, suscripcion.plan_id) if suscripcion else None
        salida.append(SolicitudPagoPropiaResponse(
            id=solicitud.id,
            suscripcion_id=solicitud.suscripcion_id,
            alumno_id=suscripcion.alumno_id if suscripcion else 0,
            plan=plan.nombre if plan else "Plan no disponible",
            monto=solicitud.monto,
            medio_pago=solicitud.medio_pago,
            estado=solicitud.estado,
            observacion_admin=solicitud.observacion_admin,
            creado_en=solicitud.creado_en.isoformat(),
            revisado_en=solicitud.revisado_en.isoformat() if solicitud.revisado_en else None,
            tiene_comprobante=bool(solicitud.comprobante),
        ))
    return salida


@portal_router.get("/mis-solicitudes-pago/{solicitud_id}/comprobante")
def ver_comprobante_propio(
    solicitud_id: int,
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    if current_user.rol not in {"alumno", "acudiente"}:
        raise HTTPException(status_code=403, detail="Este comprobante es solo para deportistas y acudientes.")
    vinculados = alumnos_vinculados(db, current_user) or []
    solicitud = db.query(models.SolicitudPagoModel).join(
        models.SuscripcionModel,
        models.SolicitudPagoModel.suscripcion_id == models.SuscripcionModel.id,
    ).filter(
        models.SolicitudPagoModel.id == solicitud_id,
        models.SuscripcionModel.alumno_id.in_(vinculados),
    ).first()
    if not solicitud:
        raise HTTPException(status_code=404, detail="No se encontró el comprobante de esta cuenta.")
    return _respuesta_comprobante_solicitud(solicitud)


@portal_router.get("/mis-pagos")
def mis_pagos(
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    if current_user.rol not in {"alumno", "acudiente"}:
        raise HTTPException(status_code=403, detail="Este historial es solo para deportistas y acudientes.")
    vinculados = alumnos_vinculados(db, current_user) or []
    pagos = db.query(models.PagoModel, models.AlumnoModel).join(
        models.SuscripcionModel,
        models.PagoModel.suscripcion_id == models.SuscripcionModel.id,
    ).join(
        models.AlumnoModel,
        models.SuscripcionModel.alumno_id == models.AlumnoModel.id,
    ).filter(
        models.SuscripcionModel.alumno_id.in_(vinculados)
    ).order_by(models.PagoModel.fecha_pago.desc(), models.PagoModel.id.desc()).all()
    return [
        {
            "id": pago.id,
            "alumno_id": alumno.id,
            "alumno": alumno.nombre_completo,
            "monto": pago.monto,
            "metodo_pago": pago.metodo_pago,
            "fecha_pago": pago.fecha_pago,
            "referencia": pago.referencia,
        }
        for pago, alumno in pagos
    ]


@portal_router.get("/mis-pagos/{pago_id}/recibo", response_class=HTMLResponse)
def recibo_propio(
    pago_id: int,
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    if current_user.rol not in {"alumno", "acudiente"}:
        raise HTTPException(status_code=403, detail="Este recibo es solo para deportistas y acudientes.")
    vinculados = alumnos_vinculados(db, current_user) or []
    pago = db.query(models.PagoModel).join(
        models.SuscripcionModel,
        models.PagoModel.suscripcion_id == models.SuscripcionModel.id,
    ).filter(
        models.PagoModel.id == pago_id,
        models.SuscripcionModel.alumno_id.in_(vinculados),
    ).first()
    if not pago:
        raise HTTPException(status_code=404, detail="No se encontró un pago asociado a tus fichas.")
    return recibo_pago(pago_id, db, current_user)


@router.get(
    "/solicitudes",
    response_model=list[SolicitudPagoResponse],
    dependencies=[Depends(exigir_rol("administrador"))],
)
def listar_solicitudes_pago(
    estado: Literal["Pendiente", "Aprobada", "Rechazada"] = "Pendiente",
    db: Session = Depends(get_db),
):
    solicitudes = db.query(models.SolicitudPagoModel).filter(
        models.SolicitudPagoModel.estado == estado
    ).order_by(models.SolicitudPagoModel.creado_en).all()
    salida = []
    for solicitud in solicitudes:
        suscripcion = db.get(models.SuscripcionModel, solicitud.suscripcion_id)
        alumno = db.get(models.AlumnoModel, suscripcion.alumno_id) if suscripcion else None
        plan = db.get(models.PlanModel, suscripcion.plan_id) if suscripcion else None
        usuario = db.get(models.UsuarioModel, solicitud.usuario_id)
        salida.append(SolicitudPagoResponse(
            id=solicitud.id,
            suscripcion_id=solicitud.suscripcion_id,
            alumno_id=suscripcion.alumno_id if suscripcion else 0,
            alumno=alumno.nombre_completo if alumno else "Deportista no disponible",
            plan=plan.nombre if plan else "Plan no disponible",
            usuario=usuario.username if usuario else "Usuario no disponible",
            monto=solicitud.monto,
            medio_pago=solicitud.medio_pago,
            referencia=solicitud.referencia,
            estado=solicitud.estado,
            observacion_admin=solicitud.observacion_admin,
            creado_en=solicitud.creado_en.isoformat(),
        ))
    return salida


@router.get(
    "/solicitudes/{solicitud_id}/comprobante",
    dependencies=[Depends(exigir_rol("administrador"))],
)
def ver_comprobante_solicitud(solicitud_id: int, db: Session = Depends(get_db)):
    solicitud = db.get(models.SolicitudPagoModel, solicitud_id)
    if not solicitud:
        raise HTTPException(status_code=404, detail="La solicitud de pago no existe.")
    return _respuesta_comprobante_solicitud(solicitud)


def _respuesta_comprobante_solicitud(solicitud):
    extension = {
        "application/pdf": "pdf",
        "image/png": "png",
        "image/jpeg": "jpg",
    }[solicitud.tipo_archivo]
    return Response(
        content=solicitud.comprobante,
        media_type=solicitud.tipo_archivo,
        headers={
            "Content-Disposition": f'inline; filename="comprobante-{solicitud.id}.{extension}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get(
    "/transacciones-wompi",
    response_model=list[WompiTransactionResponse],
    dependencies=[Depends(exigir_rol("administrador"))],
)
def listar_transacciones_wompi(db: Session = Depends(get_db)):
    transacciones = db.query(models.TransaccionWompiModel).order_by(
        models.TransaccionWompiModel.creado_en.desc()
    ).all()
    salida = []
    for transaccion in transacciones:
        suscripcion = db.get(models.SuscripcionModel, transaccion.suscripcion_id)
        salida.append(WompiTransactionResponse(
            id=transaccion.id,
            suscripcion_id=transaccion.suscripcion_id,
            alumno_id=suscripcion.alumno_id if suscripcion else 0,
            referencia=transaccion.referencia,
            monto=transaccion.monto,
            estado=transaccion.estado,
            creado_en=transaccion.creado_en.isoformat(),
            pago_id=transaccion.pago_id,
        ))
    return salida


@router.post(
    "/solicitudes/{solicitud_id}/aprobar",
    dependencies=[Depends(exigir_rol("administrador"))],
)
def aprobar_solicitud_pago(
    solicitud_id: int,
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    solicitud = db.query(models.SolicitudPagoModel).filter(
        models.SolicitudPagoModel.id == solicitud_id
    ).with_for_update().first()
    if not solicitud:
        raise HTTPException(status_code=404, detail="La solicitud de pago no existe.")
    if solicitud.estado != "Pendiente":
        raise HTTPException(status_code=409, detail="La solicitud ya fue revisada.")

    suscripcion = db.query(models.SuscripcionModel).filter(
        models.SuscripcionModel.id == solicitud.suscripcion_id
    ).with_for_update().first()
    plan = db.get(models.PlanModel, suscripcion.plan_id) if suscripcion else None
    if not suscripcion or not plan:
        raise HTTPException(status_code=409, detail="No se encontró el plan o la membresía de la solicitud.")
    saldo_actual = calcular_saldo_suscripcion(db, suscripcion, plan)
    saldo_pendiente = saldo_actual["saldo_pendiente"]
    if (
        (suscripcion.fecha_fin < date.today() or saldo_actual["recargo_extemporaneo"] > 0)
        and solicitud.monto != saldo_pendiente
    ):
        raise HTTPException(
            status_code=409,
            detail=f"El pago extemporáneo debe cubrir el saldo actualizado de {saldo_pendiente}, incluido el recargo de $10.000.",
        )
    if solicitud.monto > saldo_pendiente:
        raise HTTPException(
            status_code=409,
            detail=f"El saldo pendiente cambió; el saldo actual es {saldo_pendiente}. Rechaza esta solicitud.",
        )

    pago = models.PagoModel(
        suscripcion_id=suscripcion.id,
        monto=solicitud.monto,
        fecha_pago=date.today(),
        metodo_pago=solicitud.medio_pago,
        referencia=solicitud.referencia or f"Solicitud #{solicitud.id}",
        plan_id=suscripcion.plan_id,
        periodo_inicio=suscripcion.fecha_inicio,
        periodo_fin=suscripcion.fecha_fin,
    )
    db.add(pago)
    db.flush()
    from routers.finanzas import registrar_ingreso_pago
    registrar_ingreso_pago(db, pago)
    solicitud.estado = "Aprobada"
    solicitud.pago_id = pago.id
    solicitud.revisado_por = current_user.id
    solicitud.revisado_en = datetime.now(timezone.utc)
    db.commit()
    usuario = db.get(models.UsuarioModel, solicitud.usuario_id)
    correo_notificado = _notificar_pago_aprobado(usuario, pago)
    return {
        "id": solicitud.id,
        "estado": solicitud.estado,
        "pago_id": pago.id,
        "correo_notificado": correo_notificado,
    }


@router.post(
    "/solicitudes/{solicitud_id}/rechazar",
    dependencies=[Depends(exigir_rol("administrador"))],
)
def rechazar_solicitud_pago(
    solicitud_id: int,
    datos: RechazarSolicitudPago,
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    solicitud = db.query(models.SolicitudPagoModel).filter(
        models.SolicitudPagoModel.id == solicitud_id
    ).with_for_update().first()
    if not solicitud:
        raise HTTPException(status_code=404, detail="La solicitud de pago no existe.")
    if solicitud.estado != "Pendiente":
        raise HTTPException(status_code=409, detail="La solicitud ya fue revisada.")
    solicitud.estado = "Rechazada"
    solicitud.observacion_admin = datos.observacion
    solicitud.revisado_por = current_user.id
    solicitud.revisado_en = datetime.now(timezone.utc)
    db.commit()
    return {"id": solicitud.id, "estado": solicitud.estado}


def _saldo_pendiente_actual(db: Session, suscripcion, plan):
    saldo = calcular_saldo_suscripcion(db, suscripcion, plan)
    return saldo["precio"], saldo["saldo_pendiente"]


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

    saldo_actual = calcular_saldo_suscripcion(db, suscripcion, plan)
    precio, saldo_pendiente = saldo_actual["precio"], saldo_actual["saldo_pendiente"]
    if precio <= 0:
        raise HTTPException(status_code=409, detail="La membresía es de cortesía y no requiere pago.")

    if saldo_pendiente <= 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Esta membresía ya está pagada para el periodo actual.",
        )
    if (
        (suscripcion.fecha_fin < date.today() or saldo_actual["recargo_extemporaneo"] > 0)
        and pago.monto != saldo_pendiente
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"El pago extemporáneo debe ser exactamente de {saldo_pendiente}, incluido el recargo de $10.000.",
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
    db.flush()
    from routers.finanzas import registrar_ingreso_pago
    registrar_ingreso_pago(db, nuevo_pago)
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
        else:
            precio, saldo_pendiente = _saldo_pendiente_actual(db, suscripcion, plan)
            if precio <= 0:
                mensaje = "La membresía es de cortesía y no requiere pago."
            elif saldo_pendiente <= 0:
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
        db.flush()
        from routers.finanzas import registrar_ingreso_pago
        for pago in nuevos_pagos:
            registrar_ingreso_pago(db, pago)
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
        raise HTTPException(status_code=409, detail="No se encontró el deportista o la membresía asociados al pago.")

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
<header><img src="/static/logo.png" alt="Logo de FVC Volleyball Club Noeud Sportif"><div><h1>FVC Volleyball Club Noeud Sportif</h1><p class="muted">Comprobante de pago</p></div></header>
<dl>
<div><dt>Recibo</dt><dd>#{pago.id}</dd></div>
<div><dt>Fecha de pago</dt><dd>{texto(pago.fecha_pago)}</dd></div>
<div><dt>Deportista</dt><dd>{texto(alumno.nombre_completo)}</dd></div>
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
    if db.query(models.TransaccionWompiModel.id).filter(
        models.TransaccionWompiModel.pago_id == pago.id
    ).first():
        raise HTTPException(
            status_code=409,
            detail="Este pago fue confirmado por Wompi y no se puede eliminar del historial de transacciones.",
        )

    db.delete(pago)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
