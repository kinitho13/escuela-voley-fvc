import bcrypt
from database import SessionLocal
import models

def run_seed():
    db = SessionLocal()
    try:
        # 1. Verificar o crear el usuario Administrador por defecto con todos sus campos obligatorios
        admin_user = db.query(models.UsuarioModel).filter(models.UsuarioModel.username == "admin").first()
        if not admin_user:
            password_bytes = "Admin302213".encode('utf-8')
            hashed_bytes = bcrypt.hashpw(password_bytes, bcrypt.gensalt())
            hashed_password = hashed_bytes.decode('utf-8')

            admin_user = models.UsuarioModel(
                username="admin",
                email="admin@fvc.com",
                hashed_password=hashed_password,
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
    except Exception as e:
        db.rollback()
        print(f"Error al aplicar seed data: {e}")
    finally:
        db.close()

if __name__ == "__main__":
    run_seed()
