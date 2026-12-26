from datetime import date, datetime, timezone

from sqlalchemy import Boolean, Column, Date, DateTime, Float, ForeignKey, Integer, LargeBinary, Numeric, String, Text, Time, UniqueConstraint

from database import Base


class Usuario(Base):
    __tablename__ = "usuarios"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, index=True, nullable=False)
    email = Column(String(100), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    rol = Column(String(30), default="administrador")
    activo = Column(Boolean, default=True)
    desactivado_por_mora = Column(Boolean, nullable=False, default=False, server_default="false")
    desactivado_por_ficha_incompleta = Column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    valor_hora = Column(Numeric(10, 2), nullable=False, default=0)
    token_version = Column(Integer, nullable=False, default=0, server_default="0")


UsuarioModel = Usuario


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"

    id = Column(Integer, primary_key=True, index=True)
    usuario_id = Column(Integer, ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash = Column(String(64), nullable=False, unique=True, index=True)
    creado_en = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    vence_en = Column(DateTime(timezone=True), nullable=False)
    usado_en = Column(DateTime(timezone=True), nullable=True)


PasswordResetTokenModel = PasswordResetToken


class LoginRateLimit(Base):
    __tablename__ = "login_rate_limits"

    ip_hash = Column(String(64), primary_key=True)
    attempts = Column(Integer, nullable=False, default=0)
    window_started_at = Column(DateTime(timezone=True), nullable=False)
    last_attempt_at = Column(DateTime(timezone=True), nullable=False, index=True)


LoginRateLimitModel = LoginRateLimit


class InitialAdminSetup(Base):
    __tablename__ = "initial_admin_setup"

    id = Column(Integer, primary_key=True)


InitialAdminSetupModel = InitialAdminSetup


class UsuarioAlumno(Base):
    __tablename__ = "usuarios_alumnos"
    __table_args__ = (UniqueConstraint("usuario_id", "alumno_id"),)

    id = Column(Integer, primary_key=True, index=True)
    usuario_id = Column(Integer, ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True)
    alumno_id = Column(Integer, ForeignKey("alumnos.id", ondelete="CASCADE"), nullable=False, index=True)


UsuarioAlumnoModel = UsuarioAlumno


class Alumno(Base):
    __tablename__ = "alumnos"

    id = Column(Integer, primary_key=True, index=True)
    documento = Column(String(20), unique=True, index=True, nullable=True)
    nombre_completo = Column(String(120), nullable=False)
    fecha_nacimiento = Column(Date, nullable=True)
    sexo = Column(String(20), nullable=True)
    avatar_url = Column(String(255), nullable=True)
    categoria = Column(String(50), nullable=False)
    telefono = Column(String(20), nullable=True)
    nombre_acudiente = Column(String(120), nullable=True)
    telefono_acudiente = Column(String(20), nullable=True)
    fecha_ingreso = Column(Date, default=date.today)
    activo = Column(Boolean, default=True)


AlumnoModel = Alumno


class RestriccionAccesoDeportista(Base):
    __tablename__ = "restricciones_acceso_deportistas"

    id = Column(Integer, primary_key=True, index=True)
    documento = Column(String(20), unique=True, nullable=False, index=True)
    creado_en = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    creado_por = Column(Integer, ForeignKey("usuarios.id", ondelete="SET NULL"), nullable=True)


RestriccionAccesoDeportistaModel = RestriccionAccesoDeportista


class SesionClase(Base):
    __tablename__ = "sesiones_clase"

    id = Column(Integer, primary_key=True, index=True)
    categoria = Column(String(50), index=True, nullable=False)
    fecha_hora = Column(DateTime, index=True, nullable=False)
    duracion_minutos = Column(Integer, nullable=False, default=60)
    descripcion = Column(String(255), nullable=True)
    coach_id = Column(Integer, ForeignKey("usuarios.id", ondelete="SET NULL"), nullable=True, index=True)


SesionClaseModel = SesionClase


class HorarioCoach(Base):
    __tablename__ = "horarios_coach"
    __table_args__ = (
        UniqueConstraint("coach_id", "dia_semana", "categoria", "hora_inicio"),
    )

    id = Column(Integer, primary_key=True, index=True)
    coach_id = Column(Integer, ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True)
    dia_semana = Column(Integer, nullable=False)
    categoria = Column(String(50), nullable=False)
    hora_inicio = Column(Time, nullable=False)
    hora_fin = Column(Time, nullable=False)
    creado_por = Column(Integer, ForeignKey("usuarios.id"), nullable=False)


HorarioCoachModel = HorarioCoach


class HoraTrabajadaCoach(Base):
    __tablename__ = "horas_trabajadas_coach"

    id = Column(Integer, primary_key=True, index=True)
    sesion_id = Column(Integer, ForeignKey("sesiones_clase.id", ondelete="SET NULL"), nullable=True, index=True)
    coach_id = Column(Integer, ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True)
    fecha = Column(Date, nullable=False, index=True)
    categoria = Column(String(50), nullable=False)
    hora_inicio = Column(Time, nullable=False)
    hora_fin = Column(Time, nullable=False)
    observacion = Column(String(255), nullable=True)
    registrado_por = Column(Integer, ForeignKey("usuarios.id"), nullable=False)
    creado_en = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


HoraTrabajadaCoachModel = HoraTrabajadaCoach


class MedidaAntropometrica(Base):
    __tablename__ = "medidas_antropometricas"

    id = Column(Integer, primary_key=True, index=True)
    alumno_id = Column(Integer, ForeignKey("alumnos.id", ondelete="CASCADE"), nullable=False, index=True)
    fecha = Column(Date, nullable=False, index=True)
    estatura_cm = Column(Float, nullable=False)
    peso_kg = Column(Float, nullable=False)
    masa_grasa_pct = Column(Float, nullable=False)
    imc = Column(Float, nullable=False)
    observaciones = Column(Text, nullable=True)
    creado_en = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


MedidaAntropometricaModel = MedidaAntropometrica


class DocumentoAlumno(Base):
    __tablename__ = "documentos_alumnos"

    id = Column(Integer, primary_key=True, index=True)
    alumno_id = Column(Integer, ForeignKey("alumnos.id", ondelete="CASCADE"), nullable=False, index=True)
    tipo = Column(String(80), nullable=False)
    nombre_archivo = Column(String(120), nullable=False)
    tipo_archivo = Column(String(50), nullable=False)
    contenido = Column(LargeBinary, nullable=False)
    creado_en = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


DocumentoAlumnoModel = DocumentoAlumno


class Plan(Base):
    __tablename__ = "planes"

    id = Column(Integer, primary_key=True, index=True)
    nombre = Column(String(80), index=True, nullable=False)
    descripcion = Column(String(255), nullable=True)
    precio = Column(Numeric(10, 2), nullable=False)
    duracion_dias = Column(Integer, nullable=False, default=30)
    activo = Column(Boolean, default=True)


PlanModel = Plan


class Suscripcion(Base):
    __tablename__ = "suscripciones"

    id = Column(Integer, primary_key=True, index=True)
    alumno_id = Column(Integer, ForeignKey("alumnos.id"), nullable=False)
    plan_id = Column(Integer, ForeignKey("planes.id"), nullable=False)
    precio_acordado = Column(Numeric(10, 2), nullable=True)
    duracion_acordada = Column(Integer, nullable=True)
    fecha_inicio = Column(Date, nullable=False)
    fecha_fin = Column(Date, nullable=False)
    corte_dia = Column(Integer, nullable=True)
    recargo_extemporaneo = Column(Numeric(10, 2), nullable=False, default=0)
    estado = Column(String(20), default="Activa")


SuscripcionModel = Suscripcion


class Pago(Base):
    __tablename__ = "pagos"

    id = Column(Integer, primary_key=True, index=True)
    suscripcion_id = Column(Integer, ForeignKey("suscripciones.id"), nullable=False)
    plan_id = Column(Integer, ForeignKey("planes.id"), nullable=True)
    periodo_inicio = Column(Date, nullable=True)
    periodo_fin = Column(Date, nullable=True)
    monto = Column(Numeric(10, 2), nullable=False)
    fecha_pago = Column(Date, nullable=False)
    metodo_pago = Column(String(50), nullable=False)
    referencia = Column(String(100), nullable=True)


PagoModel = Pago


class ConfiguracionPago(Base):
    __tablename__ = "configuracion_pagos"

    id = Column(Integer, primary_key=True)
    banco = Column(String(80), nullable=False, default="")
    tipo_cuenta = Column(String(40), nullable=False, default="")
    numero_cuenta = Column(String(50), nullable=False, default="")
    titular = Column(String(120), nullable=False, default="")
    documento_titular = Column(String(30), nullable=True)
    instrucciones = Column(Text, nullable=True)
    activo = Column(Boolean, nullable=False, default=False)
    numero_pago = Column(String(20), nullable=False, default="3143449998", server_default="3143449998")
    enlace_wompi = Column(
        String(255),
        nullable=True,
        default="https://checkout.wompi.co/l/VPOS_iDA50u",
    )


ConfiguracionPagoModel = ConfiguracionPago


class SolicitudPago(Base):
    __tablename__ = "solicitudes_pago"

    id = Column(Integer, primary_key=True, index=True)
    usuario_id = Column(Integer, ForeignKey("usuarios.id"), nullable=False, index=True)
    suscripcion_id = Column(Integer, ForeignKey("suscripciones.id"), nullable=False, index=True)
    monto = Column(Numeric(10, 2), nullable=False)
    medio_pago = Column(String(50), nullable=False, default="Transferencia")
    referencia = Column(String(100), nullable=True)
    nombre_archivo = Column(String(120), nullable=False)
    tipo_archivo = Column(String(30), nullable=False)
    comprobante = Column(LargeBinary, nullable=False)
    estado = Column(String(20), nullable=False, default="Pendiente", index=True)
    observacion_admin = Column(String(255), nullable=True)
    creado_en = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    revisado_en = Column(DateTime(timezone=True), nullable=True)
    revisado_por = Column(Integer, ForeignKey("usuarios.id"), nullable=True)
    pago_id = Column(Integer, ForeignKey("pagos.id"), nullable=True, unique=True)


SolicitudPagoModel = SolicitudPago


class TransaccionWompi(Base):
    __tablename__ = "transacciones_wompi"

    id = Column(Integer, primary_key=True, index=True)
    usuario_id = Column(Integer, ForeignKey("usuarios.id"), nullable=False, index=True)
    suscripcion_id = Column(Integer, ForeignKey("suscripciones.id"), nullable=False, index=True)
    referencia = Column(String(100), nullable=False, unique=True, index=True)
    monto = Column(Numeric(10, 2), nullable=False)
    estado = Column(String(20), nullable=False, default="PENDIENTE", index=True)
    wompi_transaction_id = Column(String(100), nullable=True, unique=True, index=True)
    creado_en = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    vence_en = Column(DateTime(timezone=True), nullable=False)
    pago_id = Column(Integer, ForeignKey("pagos.id"), nullable=True, unique=True)


TransaccionWompiModel = TransaccionWompi


class Asistencia(Base):
    __tablename__ = "asistencias"

    id = Column(Integer, primary_key=True, index=True)
    alumno_id = Column(Integer, ForeignKey("alumnos.id"), nullable=False)
    sesion_id = Column(Integer, ForeignKey("sesiones_clase.id", ondelete="SET NULL"), nullable=True)
    fecha = Column(Date, nullable=False)
    presente = Column(Boolean, default=True)
    observaciones = Column(String(255), nullable=True)
    coach_id = Column(Integer, ForeignKey("usuarios.id", ondelete="SET NULL"), nullable=True, index=True)


AsistenciaModel = Asistencia


class DocumentoEntrenador(Base):
    __tablename__ = "documentos_entrenador"
    __table_args__ = (UniqueConstraint("usuario_id", "tipo"),)

    id = Column(Integer, primary_key=True, index=True)
    usuario_id = Column(Integer, ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True)
    tipo = Column(String(40), nullable=False)
    nombre_archivo = Column(String(120), nullable=False)
    tipo_archivo = Column(String(50), nullable=False)
    contenido = Column(LargeBinary, nullable=False)
    creado_en = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


DocumentoEntrenadorModel = DocumentoEntrenador


class KitProducto(Base):
    __tablename__ = "kits_deportivos"

    id = Column(Integer, primary_key=True, index=True)
    tipo = Column(String(10), nullable=False, unique=True)
    nombre = Column(String(80), nullable=False)
    contenido = Column(Text, nullable=True)
    categoria_producto = Column(String(30), nullable=False, default="Kit", server_default="Kit")
    precio = Column(Numeric(10, 2), nullable=False, default=0)
    activo = Column(Boolean, nullable=False, default=True)
    imagen_contenido = Column(LargeBinary, nullable=True)
    imagen_tipo = Column(String(50), nullable=True)

    @property
    def tiene_imagen(self):
        return bool(self.imagen_contenido)


KitProductoModel = KitProducto


class SolicitudKit(Base):
    __tablename__ = "solicitudes_kit"

    id = Column(Integer, primary_key=True, index=True)
    usuario_id = Column(Integer, ForeignKey("usuarios.id"), nullable=False, index=True)
    alumno_id = Column(Integer, ForeignKey("alumnos.id"), nullable=False, index=True)
    producto_id = Column(Integer, ForeignKey("kits_deportivos.id"), nullable=False)
    monto = Column(Numeric(10, 2), nullable=False)
    talla = Column(String(20), nullable=True)
    medio_pago = Column(String(20), nullable=False)
    referencia = Column(String(100), nullable=True)
    nombre_archivo = Column(String(120), nullable=False)
    tipo_archivo = Column(String(30), nullable=False)
    comprobante = Column(LargeBinary, nullable=False)
    estado = Column(String(20), nullable=False, default="Pendiente", index=True)
    observacion_admin = Column(String(255), nullable=True)
    creado_en = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    revisado_en = Column(DateTime(timezone=True), nullable=True)
    revisado_por = Column(Integer, ForeignKey("usuarios.id"), nullable=True)
    entregado = Column(Boolean, nullable=False, default=False, server_default="false")
    fecha_entrega = Column(DateTime(timezone=True), nullable=True)
    entregado_por = Column(Integer, ForeignKey("usuarios.id"), nullable=True)


SolicitudKitModel = SolicitudKit


class ImportacionDeportistas(Base):
    __tablename__ = "importaciones_deportistas"

    id = Column(Integer, primary_key=True, index=True)
    usuario_id = Column(Integer, ForeignKey("usuarios.id"), nullable=False, index=True)
    estado = Column(String(20), nullable=False, default="Pendiente", index=True)
    etapa = Column(String(80), nullable=False, default="En cola")
    progreso = Column(Integer, nullable=False, default=0)
    total_filas = Column(Integer, nullable=False, default=0)
    filas_procesadas = Column(Integer, nullable=False, default=0)
    deportistas_importados = Column(Integer, nullable=False, default=0)
    detalle_error = Column(Text, nullable=True)
    resultado = Column(Text, nullable=True)
    creado_en = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    finalizado_en = Column(DateTime(timezone=True), nullable=True)


ImportacionDeportistasModel = ImportacionDeportistas


class MovimientoFinanciero(Base):
    __tablename__ = "movimientos_financieros"

    id = Column(Integer, primary_key=True, index=True)
    tipo = Column(String(10), nullable=False)
    categoria = Column(String(50), nullable=False)
    concepto = Column(String(160), nullable=False)
    monto = Column(Numeric(10, 2), nullable=False)
    fecha = Column(Date, nullable=False, index=True)
    referencia = Column(String(100), nullable=True)
    pago_id = Column(Integer, ForeignKey("pagos.id"), nullable=True, unique=True)
    solicitud_kit_id = Column(Integer, ForeignKey("solicitudes_kit.id"), nullable=True, unique=True)
    creado_por = Column(Integer, ForeignKey("usuarios.id"), nullable=True)


MovimientoFinancieroModel = MovimientoFinanciero
