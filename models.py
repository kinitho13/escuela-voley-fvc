from datetime import date

from sqlalchemy import Boolean, Column, Date, Float, ForeignKey, Integer, Numeric, String

from database import Base


class Usuario(Base):
    __tablename__ = "usuarios"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, index=True, nullable=False)
    email = Column(String(100), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    rol = Column(String(30), default="administrador")
    activo = Column(Boolean, default=True)


UsuarioModel = Usuario


class Alumno(Base):
    __tablename__ = "alumnos"

    id = Column(Integer, primary_key=True, index=True)
    documento = Column(String(20), unique=True, index=True, nullable=False)
    nombre_completo = Column(String(120), nullable=False)
    fecha_nacimiento = Column(Date, nullable=True)
    categoria = Column(String(50), nullable=False)
    telefono = Column(String(20), nullable=True)
    nombre_acudiente = Column(String(120), nullable=True)
    telefono_acudiente = Column(String(20), nullable=True)
    fecha_ingreso = Column(Date, default=date.today)
    activo = Column(Boolean, default=True)


AlumnoModel = Alumno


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
    fecha_inicio = Column(Date, nullable=False)
    fecha_fin = Column(Date, nullable=False)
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


class Asistencia(Base):
    __tablename__ = "asistencias"

    id = Column(Integer, primary_key=True, index=True)
    alumno_id = Column(Integer, ForeignKey("alumnos.id"), nullable=False)
    fecha = Column(Date, nullable=False)
    presente = Column(Boolean, default=True)
    observaciones = Column(String(255), nullable=True)


AsistenciaModel = Asistencia
