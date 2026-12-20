BEGIN;

-- Comprobar que el administrador actual está protegido.
DO $guard$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM public.usuarios
        WHERE id = 1
          AND username = 'camilo'
          AND email = 'admin@fvc.com'
          AND rol = 'administrador'
    ) THEN
        RAISE EXCEPTION 'No se encuentra el administrador esperado. Migracion cancelada.';
    END IF;

    IF EXISTS (
        SELECT 1 FROM public.usuarios
        WHERE id = 2
           OR username = 'profesor_juan'
           OR email = 'juan@voley.com'
    ) THEN
        RAISE EXCEPTION 'El entrenador ya existe o hay conflicto de identificadores.';
    END IF;

    IF EXISTS (SELECT 1 FROM public.alumnos)
       OR EXISTS (SELECT 1 FROM public.planes)
       OR EXISTS (SELECT 1 FROM public.suscripciones)
       OR EXISTS (SELECT 1 FROM public.pagos)
       OR EXISTS (SELECT 1 FROM public.asistencias)
    THEN
        RAISE EXCEPTION 'La base actual ya contiene datos operativos. Migracion cancelada.';
    END IF;
END
$guard$;
--
-- PostgreSQL database dump
--

\restrict ApHudIN9hJHPVm0CiKd268GCtaUh1pA73gcOCkIvZdNN9QSBeLEye8yXJaXdDdB

-- Dumped from database version 15.20
-- Dumped by pg_dump version 15.20

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Data for Name: alumnos; Type: TABLE DATA; Schema: public; Owner: postgres
--

SET SESSION AUTHORIZATION DEFAULT;

ALTER TABLE public.alumnos DISABLE TRIGGER ALL;

INSERT INTO public.alumnos (id, documento, nombre_completo, fecha_nacimiento, categoria, telefono, nombre_acudiente, telefono_acudiente, fecha_ingreso, activo) VALUES (1, '12345678', 'Ana Pérez', NULL, 'Juvenil Femenino', '3001234567', 'María Gómez', '3009876543', NULL, true);
INSERT INTO public.alumnos (id, documento, nombre_completo, fecha_nacimiento, categoria, telefono, nombre_acudiente, telefono_acudiente, fecha_ingreso, activo) VALUES (2, '99887766', 'Carlos Test Alumno', '2010-05-14', 'Sub-16 Masculino', '3101234567', 'Martha Test', '3209876543', NULL, true);
INSERT INTO public.alumnos (id, documento, nombre_completo, fecha_nacimiento, categoria, telefono, nombre_acudiente, telefono_acudiente, fecha_ingreso, activo) VALUES (3, '11223344', 'Lucia Segura', '2012-03-20', 'Sub-14 Femenino', '3119876543', NULL, NULL, NULL, true);


ALTER TABLE public.alumnos ENABLE TRIGGER ALL;

--
-- Data for Name: asistencias; Type: TABLE DATA; Schema: public; Owner: postgres
--

ALTER TABLE public.asistencias DISABLE TRIGGER ALL;

INSERT INTO public.asistencias (id, alumno_id, fecha, presente, observaciones) VALUES (1, 2, '2026-11-15', true, 'Llegó puntual y con equipamiento completo.');


ALTER TABLE public.asistencias ENABLE TRIGGER ALL;

--
-- Data for Name: planes; Type: TABLE DATA; Schema: public; Owner: postgres
--

ALTER TABLE public.planes DISABLE TRIGGER ALL;

INSERT INTO public.planes (id, nombre, precio, duracion_dias, descripcion, activo) VALUES (1, 'Plan Trimestral Elite', 150000.00, 90, 'Acceso completo a entrenamientos de martes y jueves', true);


ALTER TABLE public.planes ENABLE TRIGGER ALL;

--
-- Data for Name: suscripciones; Type: TABLE DATA; Schema: public; Owner: postgres
--

ALTER TABLE public.suscripciones DISABLE TRIGGER ALL;

INSERT INTO public.suscripciones (id, alumno_id, plan_id, fecha_inicio, fecha_fin, estado) VALUES (1, 2, 1, '2026-11-15', '2027-02-13', 'activo');
INSERT INTO public.suscripciones (id, alumno_id, plan_id, fecha_inicio, fecha_fin, estado) VALUES (2, 3, 1, '2026-11-15', '2026-12-15', 'activo');
INSERT INTO public.suscripciones (id, alumno_id, plan_id, fecha_inicio, fecha_fin, estado) VALUES (3, 3, 1, '2026-11-15', '2026-12-15', 'activo');


ALTER TABLE public.suscripciones ENABLE TRIGGER ALL;

--
-- Data for Name: pagos; Type: TABLE DATA; Schema: public; Owner: postgres
--

ALTER TABLE public.pagos DISABLE TRIGGER ALL;

INSERT INTO public.pagos (id, suscripcion_id, monto, fecha_pago, metodo_pago, referencia) VALUES (1, 1, 150000.00, '2026-11-15', 'Transferencia Bancaria', 'TRX-987654321');
INSERT INTO public.pagos (id, suscripcion_id, monto, fecha_pago, metodo_pago, referencia) VALUES (2, 2, 120000.00, '2026-11-15', 'Efectivo', 'EFECTIVO-001');
INSERT INTO public.pagos (id, suscripcion_id, monto, fecha_pago, metodo_pago, referencia) VALUES (3, 3, 120000.00, '2026-11-15', 'Efectivo', 'EFECTIVO-001');


ALTER TABLE public.pagos ENABLE TRIGGER ALL;

--
-- Name: alumnos_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.alumnos_id_seq', 3, true);


--
-- Name: asistencias_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.asistencias_id_seq', 1, true);


--
-- Name: pagos_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.pagos_id_seq', 3, true);


--
-- Name: planes_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.planes_id_seq', 1, true);


--
-- Name: suscripciones_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.suscripciones_id_seq', 3, true);


--
-- PostgreSQL database dump complete
--

\unrestrict ApHudIN9hJHPVm0CiKd268GCtaUh1pA73gcOCkIvZdNN9QSBeLEye8yXJaXdDdB

INSERT INTO public.usuarios (id, username, email, hashed_password, rol, activo) VALUES (2, 'profesor_juan', 'juan@voley.com', '$2b$12$x7w3S6aJBk5jSHS2pCUNg.Q76onNMPmkoWnnsgrZnRxyLhHuN34R6', 'entrenador', 't');

-- Verificar que se recuperaron todos los registros esperados.
DO $verify$
BEGIN
    IF (SELECT COUNT(*) FROM public.usuarios) <> 2
       OR (SELECT COUNT(*) FROM public.alumnos) <> 3
       OR (SELECT COUNT(*) FROM public.planes) <> 1
       OR (SELECT COUNT(*) FROM public.suscripciones) <> 3
       OR (SELECT COUNT(*) FROM public.pagos) <> 3
       OR (SELECT COUNT(*) FROM public.asistencias) <> 1
    THEN
        RAISE EXCEPTION 'La verificacion de registros fallo.';
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM public.usuarios
        WHERE id = 1 AND username = 'camilo'
    ) OR NOT EXISTS (
        SELECT 1 FROM public.usuarios
        WHERE id = 2 AND username = 'profesor_juan'
    ) THEN
        RAISE EXCEPTION 'No se encontraron los dos usuarios esperados.';
    END IF;
END
$verify$;

-- Sincronizar las secuencias de identificadores.
SELECT setval(pg_get_serial_sequence('public.usuarios', 'id'),
              (SELECT MAX(id) FROM public.usuarios), true);

SELECT setval(pg_get_serial_sequence('public.alumnos', 'id'),
              (SELECT MAX(id) FROM public.alumnos), true);

SELECT setval(pg_get_serial_sequence('public.planes', 'id'),
              (SELECT MAX(id) FROM public.planes), true);

SELECT setval(pg_get_serial_sequence('public.suscripciones', 'id'),
              (SELECT MAX(id) FROM public.suscripciones), true);

SELECT setval(pg_get_serial_sequence('public.pagos', 'id'),
              (SELECT MAX(id) FROM public.pagos), true);

SELECT setval(pg_get_serial_sequence('public.asistencias', 'id'),
              (SELECT MAX(id) FROM public.asistencias), true);

COMMIT;
