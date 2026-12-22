import os
import logging
import smtplib
import ssl
from email.message import EmailMessage

import requests

logger = logging.getLogger(__name__)


class EmailError(RuntimeError):
    pass


class EmailConfigurationError(EmailError):
    pass


class EmailDeliveryError(EmailError):
    pass


def validar_configuracion_smtp():
    proveedor = os.getenv("EMAIL_PROVIDER", "smtp").strip().lower()
    if proveedor == "brevo":
        faltantes = [
            variable
            for variable in ("BREVO_API_KEY", "BREVO_SENDER_EMAIL")
            if not os.getenv(variable, "").strip()
        ]
        if faltantes:
            raise EmailConfigurationError(
                f"Falta configurar el envío de correo: {', '.join(faltantes)}."
            )
        remitente = os.environ["BREVO_SENDER_EMAIL"].strip()
        if not _direccion_valida(remitente):
            raise EmailConfigurationError("BREVO_SENDER_EMAIL no es válido.")
        return None
    if proveedor != "smtp":
        raise EmailConfigurationError("EMAIL_PROVIDER debe ser 'smtp' o 'brevo'.")

    faltantes = [
        variable
        for variable in ("SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD")
        if not os.getenv(variable, "").strip()
    ]
    if faltantes:
        raise EmailConfigurationError(
            f"Falta configurar el envío de correo: {', '.join(faltantes)}."
        )
    try:
        puerto = int(os.environ["SMTP_PORT"])
    except ValueError as error:
        raise EmailConfigurationError("SMTP_PORT debe ser un número.") from error
    if not 1 <= puerto <= 65535:
        raise EmailConfigurationError("SMTP_PORT está fuera del rango válido.")
    return puerto


def _direccion_valida(direccion: str) -> bool:
    return (
        bool(direccion.strip())
        and "@" in direccion
        and not any(caracter in direccion for caracter in "\r\n")
    )


def _enviar_por_brevo(destinatario: str, asunto: str, cuerpo: str):
    remitente = os.environ["BREVO_SENDER_EMAIL"].strip()
    nombre_remitente = os.getenv(
        "BREVO_SENDER_NAME", "FVC Volleyball Club Noeud Sportif"
    ).strip()
    if not _direccion_valida(destinatario) or any(
        caracter in nombre_remitente for caracter in "\r\n"
    ):
        raise EmailConfigurationError("El remitente o destinatario del correo no es válido.")

    try:
        respuesta = requests.post(
            "https://api.brevo.com/v3/smtp/email",
            headers={
                "accept": "application/json",
                "api-key": os.environ["BREVO_API_KEY"].strip(),
                "content-type": "application/json",
            },
            json={
                "sender": {"email": remitente, "name": nombre_remitente},
                "to": [{"email": destinatario.strip()}],
                "subject": asunto,
                "textContent": cuerpo,
            },
            timeout=15,
        )
        respuesta.raise_for_status()
        logger.info("[CORREO] Brevo aceptó el mensaje.")
    except requests.HTTPError as error:
        logger.error("[CORREO] Brevo rechazó el mensaje.")
        estado = error.response.status_code if error.response is not None else "desconocido"
        raise EmailDeliveryError(f"Brevo rechazó el correo (HTTP {estado}).") from error
    except requests.RequestException as error:
        logger.error("[CORREO] Falló la comunicación con Brevo.")
        raise EmailDeliveryError("No se pudo entregar el correo mediante Brevo.") from error


def enviar_correo(destinatario: str, asunto: str, cuerpo: str):
    puerto = validar_configuracion_smtp()
    if os.getenv("EMAIL_PROVIDER", "smtp").strip().lower() == "brevo":
        _enviar_por_brevo(destinatario, asunto, cuerpo)
        return

    host = os.environ["SMTP_HOST"].strip()
    usuario = os.environ["SMTP_USER"].strip()
    contrasena = os.environ["SMTP_PASSWORD"]
    remitente = os.getenv("SMTP_FROM", "").strip() or usuario
    if not _direccion_valida(destinatario) or not _direccion_valida(remitente):
        raise EmailConfigurationError("El remitente o destinatario del correo no es válido.")

    mensaje = EmailMessage()
    mensaje["From"] = remitente
    mensaje["To"] = destinatario.strip()
    mensaje["Subject"] = asunto
    mensaje.set_content(cuerpo)
    contexto = ssl.create_default_context()

    try:
        if puerto == 465:
            with smtplib.SMTP_SSL(host, puerto, context=contexto, timeout=15) as servidor:
                servidor.login(usuario, contrasena)
                servidor.send_message(mensaje)
                logger.info("[CORREO] SMTP aceptó el mensaje.")
        else:
            with smtplib.SMTP(host, puerto, timeout=15) as servidor:
                servidor.ehlo()
                servidor.starttls(context=contexto)
                servidor.ehlo()
                servidor.login(usuario, contrasena)
                servidor.send_message(mensaje)
                logger.info("[CORREO] SMTP aceptó el mensaje.")
    except smtplib.SMTPAuthenticationError as error:
        logger.error("[CORREO] Error de autenticación SMTP.")
        raise EmailDeliveryError(
            "El servidor SMTP rechazó la autenticación. Verifica el usuario, la clave y la IP autorizada."
        ) from error
    except (OSError, smtplib.SMTPException) as error:
        logger.error("[CORREO] Falló el envío SMTP.")
        raise EmailDeliveryError("No se pudo entregar el correo por SMTP.") from error
