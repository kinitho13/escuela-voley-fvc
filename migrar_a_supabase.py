from pathlib import Path

from sqlalchemy import MetaData, create_engine, func, insert, select, text

from database import Base, engine
import models


SOURCE_DATABASE = Path(__file__).resolve().with_name("voley.db")


def migrar():
    if engine.dialect.name != "postgresql":
        raise RuntimeError("La base destino no está configurada como PostgreSQL.")
    if not SOURCE_DATABASE.is_file():
        raise FileNotFoundError(f"No se encontró la base local {SOURCE_DATABASE.name}.")

    source_engine = create_engine(f"sqlite:///{SOURCE_DATABASE}")
    try:
        source_metadata = MetaData()
        source_metadata.reflect(bind=source_engine)
        tablas_destino = list(Base.metadata.sorted_tables)
        nombres_destino = {tabla.name for tabla in tablas_destino}
        nombres_origen = set(source_metadata.tables)
        tablas_desconocidas = nombres_origen - nombres_destino
        if tablas_desconocidas:
            raise RuntimeError(
                "La base local contiene tablas sin modelo de destino: "
                + ", ".join(sorted(tablas_desconocidas))
                + ". No se inició la migración."
            )
        tablas_esenciales_faltantes = {"usuarios", "alumnos"} - nombres_origen
        if tablas_esenciales_faltantes:
            raise RuntimeError(
                "Faltan tablas esenciales en la base local: "
                + ", ".join(sorted(tablas_esenciales_faltantes))
            )

        Base.metadata.create_all(bind=engine)
        conteos = {}
        with source_engine.connect() as source, engine.begin() as destination:
            for tabla in tablas_destino:
                destino_con_datos = destination.execute(
                    select(text("count(*)")).select_from(tabla)
                ).scalar_one()
                if destino_con_datos:
                    raise RuntimeError(
                        f"La tabla destino '{tabla.name}' ya contiene datos; "
                        "no se modificó ninguna tabla."
                    )

            for tabla in tablas_destino:
                if tabla.name not in source_metadata.tables:
                    conteos[tabla.name] = 0
                    continue
                tabla_origen = source_metadata.tables[tabla.name]
                columnas_origen = set(tabla_origen.columns.keys())
                columnas_destino = set(tabla.columns.keys())
                columnas_sin_destino = columnas_origen - columnas_destino
                if columnas_sin_destino:
                    raise RuntimeError(
                        f"No se puede migrar '{tabla.name}'; hay columnas sin modelo "
                        "de destino: "
                        + ", ".join(sorted(columnas_sin_destino))
                    )
                columnas_requeridas_sin_origen = [
                    columna.name
                    for columna in tabla.columns
                    if columna.name not in columnas_origen
                    and not columna.nullable
                    and columna.default is None
                    and columna.server_default is None
                    and not columna.primary_key
                ]
                hay_filas = source.execute(
                    select(text("1")).select_from(tabla_origen).limit(1)
                ).first()
                if hay_filas and columnas_requeridas_sin_origen:
                    raise RuntimeError(
                        f"No se puede migrar '{tabla.name}'; faltan columnas "
                        "obligatorias en el origen: "
                        + ", ".join(columnas_requeridas_sin_origen)
                    )
                filas_origen = source.execution_options(stream_results=True).execute(
                    select(tabla_origen)
                ).mappings()
                cantidad = 0
                while registros := filas_origen.fetchmany(20):
                    registros_destino = [
                        {
                            nombre: valor
                            for nombre, valor in fila.items()
                            if nombre in columnas_destino
                        }
                        for fila in registros
                    ]
                    destination.execute(insert(tabla), registros_destino)
                    cantidad += len(registros_destino)
                conteos[tabla.name] = cantidad

            for tabla in tablas_destino:
                if "id" not in tabla.primary_key.columns:
                    continue
                valor_maximo = destination.execute(
                    select(func.max(tabla.c.id))
                ).scalar_one()
                if valor_maximo is None:
                    continue
                secuencia = destination.execute(
                    text("SELECT pg_get_serial_sequence(:tabla, 'id')"),
                    {"tabla": tabla.name},
                ).scalar_one()
                if secuencia:
                    destination.execute(
                        text(
                            "SELECT setval(CAST(:secuencia AS regclass), :valor, true)"
                        ),
                        {"secuencia": secuencia, "valor": valor_maximo},
                    )
        return conteos
    finally:
        source_engine.dispose()


if __name__ == "__main__":
    for tabla, cantidad in migrar().items():
        print(f"{tabla}: {cantidad} registros copiados")
    print("Migración completada; la base SQLite original no fue modificada.")
