-- 1. Tabla de Alumnos / Jugadores
CREATE TABLE IF NOT EXISTS alumnos (
    id SERIAL PRIMARY KEY,
    documento VARCHAR(20) UNIQUE NOT NULL,
    nombre_completo VARCHAR(120) NOT NULL,
    fecha_nacimiento DATE,
    categoria VARCHAR(50) NOT NULL,
    telefono VARCHAR(20),
    nombre_acudiente VARCHAR(120),
    telefono_acudiente VARCHAR(20),
    fecha_ingreso DATE DEFAULT CURRENT_DATE,
    activo BOOLEAN DEFAULT TRUE
);

-- 2. Tabla de Planes / Tarifas
CREATE TABLE IF NOT EXISTS planes (
    id SERIAL PRIMARY KEY,
    nombre VARCHAR(80) NOT NULL,
    valor NUMERIC(10, 2) NOT NULL,
    dias_duracion INT DEFAULT 30
);

-- 3. Tabla de Suscripciones (Control de vigencia)
CREATE TABLE IF NOT EXISTS suscripciones (
    id SERIAL PRIMARY KEY,
    alumno_id INT REFERENCES alumnos(id) ON DELETE CASCADE,
    plan_id INT REFERENCES planes(id),
    fecha_inicio DATE NOT NULL,
    fecha_vencimiento DATE NOT NULL,
    estado VARCHAR(20) DEFAULT 'AL_DIA'
);

-- 4. Tabla de Registro de Pagos (Protegida con NUMERIC financiero)
CREATE TABLE IF NOT EXISTS pagos (
    id SERIAL PRIMARY KEY,
    alumno_id INT REFERENCES alumnos(id) ON DELETE CASCADE,
    suscripcion_id INT REFERENCES suscripciones(id),
    monto NUMERIC(10, 2) NOT NULL,
    fecha_pago TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    periodo_pagado VARCHAR(30) NOT NULL,
    metodo_pago VARCHAR(30) NOT NULL,
    referencia_comprobante VARCHAR(80),
    observaciones TEXT
);

-- 5. Tabla de Asistencias (Con restricción UNIQUE anti-duplicados por día)
CREATE TABLE IF NOT EXISTS asistencias (
    id SERIAL PRIMARY KEY,
    alumno_id INT REFERENCES alumnos(id) ON DELETE CASCADE,
    fecha_entrenamiento DATE DEFAULT CURRENT_DATE,
    hora_registro TIME DEFAULT CURRENT_TIME,
    estado_asistencia VARCHAR(20) NOT NULL,
    observacion VARCHAR(150),
    UNIQUE(alumno_id, fecha_entrenamiento)
);
