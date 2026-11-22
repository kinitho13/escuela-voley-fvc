from pathlib import Path

from sqlalchemy import MetaData, Table, insert, select, text

from database import Base, engine
import models


SOURCE_DATABASE = Path(__file__).resolve().with_name("voley.db")
TABLE_ORDER = ("usuarios", "alumnos", "planes", "suscripciones", "pagos", "asistencias")


def migrar():
    if engine.dialect.name != "postgresql":
        raise RuntimeError("La base destino no está configurada como PostgreSQL.")
    if not SOURCE_DATABASE.is_file():
        raise FileNotFoundError(f"No se encontró la base local {SOURCE_DATABASE.name}.")

    source_url = f"sqlite:///{SOURCE_DATABASE}"
    from sqlalchemy import create_engine

    source_engine = create_engine(source_url)
    try:
        Base.metadata.create_all(bind=engine)
        source_metadata = MetaData()
        source_metadata.reflect(bind=source_engine, only=TABLE_ORDER)

        missing_tables = set(TABLE_ORDER) - source_metadata.tables.keys()
        if missing_tables:
            raise RuntimeError("Faltan tablas en la base local: " + ", ".join(sorted(missing_tables)))

        copied_counts = {}
        with source_engine.connect() as source, engine.begin() as destination:
            for table_name in TABLE_ORDER:
                target_table = Base.metadata.tables[table_name]
                destination_count = destination.execute(
                    select(text("count(*)")).select_from(target_table)
                ).scalar_one()
                if destination_count:
                    raise RuntimeError(
                        f"La tabla destino '{table_name}' ya contiene datos; no se modificó ninguna tabla."
                    )

            for table_name in TABLE_ORDER:
                source_table = source_metadata.tables[table_name]
                target_table = Base.metadata.tables[table_name]
                rows = source.execute(select(source_table)).mappings().all()
                target_columns = {column.name for column in target_table.columns}
                records = [
                    {key: value for key, value in row.items() if key in target_columns}
                    for row in rows
                ]
                if records:
                    destination.execute(insert(target_table), records)
                copied_counts[table_name] = len(records)

            quote = engine.dialect.identifier_preparer.quote
            for table_name in TABLE_ORDER:
                target_table = Base.metadata.tables[table_name]
                if "id" not in target_table.primary_key.columns:
                    continue
                quoted_table = quote(table_name)
                destination.execute(
                    text(
                        f"""
                        SELECT setval(
                            pg_get_serial_sequence(:table_name, 'id'),
                            COALESCE((SELECT MAX(id) FROM {quoted_table}), 1),
                            EXISTS(SELECT 1 FROM {quoted_table})
                        )
                        """
                    ),
                    {"table_name": table_name},
                )
        return copied_counts
    finally:
        source_engine.dispose()


if __name__ == "__main__":
    for table, count in migrar().items():
        print(f"{table}: {count} registros copiados")
    print("Migración completada; la base SQLite original no fue modificada.")
