import email_service
import pytest


def test_enviar_correo_usa_starttls_y_autentica(monkeypatch):
    mensajes = []
    eventos = []

    class ServidorSmtpFalso:
        def __init__(self, host, port, timeout):
            eventos.append(("conexion", host, port, timeout))

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc_value, traceback):
            return False

        def ehlo(self):
            eventos.append(("ehlo",))

        def starttls(self, context):
            eventos.append(("starttls", context))

        def login(self, usuario, contrasena):
            eventos.append(("login", usuario, contrasena))

        def send_message(self, mensaje):
            mensajes.append(mensaje)

    monkeypatch.setenv("EMAIL_PROVIDER", "smtp")
    monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_USER", "mailer@example.com")
    monkeypatch.setenv("SMTP_PASSWORD", "test-secret")
    monkeypatch.setenv("SMTP_FROM", "mailer@example.com")
    monkeypatch.setattr(email_service.smtplib, "SMTP", ServidorSmtpFalso)
    monkeypatch.setattr(email_service.ssl, "create_default_context", lambda: "tls-context")

    email_service.enviar_correo("destino@example.com", "Aviso", "Mensaje de prueba")

    assert eventos[0] == ("conexion", "smtp.example.com", 587, 15)
    assert eventos.count(("ehlo",)) == 2
    assert eventos[1] == ("ehlo",)
    assert eventos[2] == ("starttls", "tls-context")
    assert mensajes[0]["To"] == "destino@example.com"
    assert mensajes[0]["Subject"] == "Aviso"


def test_error_de_autenticacion_smtp_indica_revisar_la_ip(monkeypatch):
    class ServidorSmtpFalso:
        def __init__(self, host, port, timeout):
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc_value, traceback):
            return False

        def ehlo(self):
            pass

        def starttls(self, context):
            pass

        def login(self, usuario, contrasena):
            raise email_service.smtplib.SMTPAuthenticationError(525, b"Unauthorized IP address")

    monkeypatch.setenv("EMAIL_PROVIDER", "smtp")
    monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_USER", "mailer@example.com")
    monkeypatch.setenv("SMTP_PASSWORD", "test-secret")
    monkeypatch.setattr(email_service.smtplib, "SMTP", ServidorSmtpFalso)
    monkeypatch.setattr(email_service.ssl, "create_default_context", lambda: "tls-context")

    with pytest.raises(email_service.EmailDeliveryError, match="IP autorizada"):
        email_service.enviar_correo("destino@example.com", "Aviso", "Mensaje")


def test_enviar_correo_usa_api_https_de_brevo(monkeypatch):
    solicitudes = []

    class RespuestaFalsa:
        def raise_for_status(self):
            pass

    def post(url, **kwargs):
        solicitudes.append((url, kwargs))
        return RespuestaFalsa()

    monkeypatch.setenv("EMAIL_PROVIDER", "brevo")
    monkeypatch.setenv("BREVO_API_KEY", "test-api-key")
    monkeypatch.setenv("BREVO_SENDER_EMAIL", "club@example.com")
    monkeypatch.setattr(email_service.requests, "post", post)

    email_service.enviar_correo("destino@example.com", "Aviso", "Mensaje")

    url, solicitud = solicitudes[0]
    assert url == "https://api.brevo.com/v3/smtp/email"
    assert solicitud["headers"]["api-key"] == "test-api-key"
    assert solicitud["json"]["sender"]["email"] == "club@example.com"
    assert solicitud["json"]["to"] == [{"email": "destino@example.com"}]
    assert solicitud["json"]["textContent"] == "Mensaje"
