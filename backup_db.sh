#!/bin/bash

# Configuración
CONTAINER_NAME="voley_postgres"
DB_NAME="escuela_voley"
BACKUP_DIR="./backups"

# Crear directorio de respaldos si no existe
mkdir -p $BACKUP_DIR

# Obtener automáticamente el usuario de PostgreSQL desde el contenedor Docker
DB_USER=$(sudo docker inspect $CONTAINER_NAME --format='{{range .Config.Env}}{{println .}}{{end}}' | grep '^POSTGRES_USER=' | cut -d'=' -f2)

# Si no encuentra la variable, usa 'postgres' por defecto
if [ -z "$DB_USER" ]; then
    DB_USER="postgres"
fi

# Generar marca de tiempo
TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
BACKUP_FILE="$BACKUP_DIR/voley_backup_$TIMESTAMP.sql"

echo "📦 Iniciando respaldo de la base de datos '$DB_NAME' (Usuario: $DB_USER)..."

# Ejecutar pg_dump de forma limpia
sudo docker exec $CONTAINER_NAME pg_dump -U "$DB_USER" "$DB_NAME" > "$BACKUP_FILE"

if [ $? -eq 0 ]; then
    echo "✅ Respaldo completado exitosamente: $BACKUP_FILE"
else
    echo "❌ Error al generar el respaldo de la base de datos."
    exit 1
fi
