import os

from sqlalchemy.exc import SQLAlchemyError

from database import SessionLocal
import models
from routers.auth import obtener_password_hash

def run_seed():
    db = SessionLocal()
    try:
        # Create the initial administrator only when an explicit secret is supplied.
        admin_user = db.query(models.UsuarioModel).filter(models.UsuarioModel.username == "admin").first()
        if not admin_user:
            password = os.getenv("SEED_ADMIN_PASSWORD", "")
            if not password:
                raise RuntimeError(
                    "Define SEED_ADMIN_PASSWORD para crear la cuenta inicial."
                )

            admin_user = models.UsuarioModel(
                username="admin",
                email="admin@fvc.com",
                hashed_password=obtener_password_hash(password),
                rol="administrador",
                activo=True
            )
            db.add(admin_user)
            print("-> Usuario administrador creado para FVC.")
        else:
            print("-> El usuario administrador ya existe.")

        # 2. Crear planes iniciales si la tabla está vacía
        planes_count = db.query(models.PlanModel).count()
        if planes_count == 0:
            planes_iniciales = [
                models.PlanModel(nombre="Mensual Basico", precio=50.0, duracion_dias=30),
                models.PlanModel(nombre="Trimestral Pro", precio=130.0, duracion_dias=90)
            ]
            db.add_all(planes_iniciales)
            print("-> Planes iniciales creados para FVC.")
        else:
            print("-> Los planes ya están inicializados.")

        db.commit()
        print("¡Seed data aplicado correctamente en FVC!")
    except SQLAlchemyError:
        db.rollback()
        raise
    finally:
        db.close()

if __name__ == "__main__":
    run_seed()
