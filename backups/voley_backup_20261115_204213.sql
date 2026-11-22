--
-- PostgreSQL database dump
--

\restrict f4LSjwyb5vAc6gbEoPDUa1Ua87hD843HjKjoeArpYcDcSTQak7bbSvFk6krPYzI

-- Dumped from database version 16.16
-- Dumped by pg_dump version 16.16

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

SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: alumnos; Type: TABLE; Schema: public; Owner: voley_admin
--

CREATE TABLE public.alumnos (
    id integer NOT NULL,
    documento character varying(20) NOT NULL,
    nombre_completo character varying(120) NOT NULL,
    fecha_nacimiento date,
    categoria character varying(50) NOT NULL,
    telefono character varying(20),
    nombre_acudiente character varying(120),
    telefono_acudiente character varying(20),
    fecha_ingreso date,
    activo boolean
);


ALTER TABLE public.alumnos OWNER TO voley_admin;

--
-- Name: alumnos_id_seq; Type: SEQUENCE; Schema: public; Owner: voley_admin
--

CREATE SEQUENCE public.alumnos_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.alumnos_id_seq OWNER TO voley_admin;

--
-- Name: alumnos_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: voley_admin
--

ALTER SEQUENCE public.alumnos_id_seq OWNED BY public.alumnos.id;


--
-- Name: asistencias; Type: TABLE; Schema: public; Owner: voley_admin
--

CREATE TABLE public.asistencias (
    id integer NOT NULL,
    alumno_id integer NOT NULL,
    fecha date NOT NULL,
    presente boolean,
    observaciones character varying(255)
);


ALTER TABLE public.asistencias OWNER TO voley_admin;

--
-- Name: asistencias_id_seq; Type: SEQUENCE; Schema: public; Owner: voley_admin
--

CREATE SEQUENCE public.asistencias_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.asistencias_id_seq OWNER TO voley_admin;

--
-- Name: asistencias_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: voley_admin
--

ALTER SEQUENCE public.asistencias_id_seq OWNED BY public.asistencias.id;


--
-- Name: pagos; Type: TABLE; Schema: public; Owner: voley_admin
--

CREATE TABLE public.pagos (
    id integer NOT NULL,
    suscripcion_id integer NOT NULL,
    monto numeric(10,2) NOT NULL,
    fecha_pago date NOT NULL,
    metodo_pago character varying(50) NOT NULL,
    referencia character varying(100)
);


ALTER TABLE public.pagos OWNER TO voley_admin;

--
-- Name: pagos_id_seq; Type: SEQUENCE; Schema: public; Owner: voley_admin
--

CREATE SEQUENCE public.pagos_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.pagos_id_seq OWNER TO voley_admin;

--
-- Name: pagos_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: voley_admin
--

ALTER SEQUENCE public.pagos_id_seq OWNED BY public.pagos.id;


--
-- Name: planes; Type: TABLE; Schema: public; Owner: voley_admin
--

CREATE TABLE public.planes (
    id integer NOT NULL,
    nombre character varying(100) NOT NULL,
    precio numeric(10,2) NOT NULL,
    duracion_dias integer NOT NULL,
    descripcion character varying(255),
    activo boolean
);


ALTER TABLE public.planes OWNER TO voley_admin;

--
-- Name: planes_id_seq; Type: SEQUENCE; Schema: public; Owner: voley_admin
--

CREATE SEQUENCE public.planes_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.planes_id_seq OWNER TO voley_admin;

--
-- Name: planes_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: voley_admin
--

ALTER SEQUENCE public.planes_id_seq OWNED BY public.planes.id;


--
-- Name: suscripciones; Type: TABLE; Schema: public; Owner: voley_admin
--

CREATE TABLE public.suscripciones (
    id integer NOT NULL,
    alumno_id integer NOT NULL,
    plan_id integer NOT NULL,
    fecha_inicio date NOT NULL,
    fecha_fin date NOT NULL,
    estado character varying(20)
);


ALTER TABLE public.suscripciones OWNER TO voley_admin;

--
-- Name: suscripciones_id_seq; Type: SEQUENCE; Schema: public; Owner: voley_admin
--

CREATE SEQUENCE public.suscripciones_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.suscripciones_id_seq OWNER TO voley_admin;

--
-- Name: suscripciones_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: voley_admin
--

ALTER SEQUENCE public.suscripciones_id_seq OWNED BY public.suscripciones.id;


--
-- Name: usuarios; Type: TABLE; Schema: public; Owner: voley_admin
--

CREATE TABLE public.usuarios (
    id integer NOT NULL,
    username character varying(50) NOT NULL,
    email character varying(100) NOT NULL,
    hashed_password character varying(255) NOT NULL,
    rol character varying(30),
    activo boolean
);


ALTER TABLE public.usuarios OWNER TO voley_admin;

--
-- Name: usuarios_id_seq; Type: SEQUENCE; Schema: public; Owner: voley_admin
--

CREATE SEQUENCE public.usuarios_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.usuarios_id_seq OWNER TO voley_admin;

--
-- Name: usuarios_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: voley_admin
--

ALTER SEQUENCE public.usuarios_id_seq OWNED BY public.usuarios.id;


--
-- Name: alumnos id; Type: DEFAULT; Schema: public; Owner: voley_admin
--

ALTER TABLE ONLY public.alumnos ALTER COLUMN id SET DEFAULT nextval('public.alumnos_id_seq'::regclass);


--
-- Name: asistencias id; Type: DEFAULT; Schema: public; Owner: voley_admin
--

ALTER TABLE ONLY public.asistencias ALTER COLUMN id SET DEFAULT nextval('public.asistencias_id_seq'::regclass);


--
-- Name: pagos id; Type: DEFAULT; Schema: public; Owner: voley_admin
--

ALTER TABLE ONLY public.pagos ALTER COLUMN id SET DEFAULT nextval('public.pagos_id_seq'::regclass);


--
-- Name: planes id; Type: DEFAULT; Schema: public; Owner: voley_admin
--

ALTER TABLE ONLY public.planes ALTER COLUMN id SET DEFAULT nextval('public.planes_id_seq'::regclass);


--
-- Name: suscripciones id; Type: DEFAULT; Schema: public; Owner: voley_admin
--

ALTER TABLE ONLY public.suscripciones ALTER COLUMN id SET DEFAULT nextval('public.suscripciones_id_seq'::regclass);


--
-- Name: usuarios id; Type: DEFAULT; Schema: public; Owner: voley_admin
--

ALTER TABLE ONLY public.usuarios ALTER COLUMN id SET DEFAULT nextval('public.usuarios_id_seq'::regclass);


--
-- Data for Name: alumnos; Type: TABLE DATA; Schema: public; Owner: voley_admin
--

COPY public.alumnos (id, documento, nombre_completo, fecha_nacimiento, categoria, telefono, nombre_acudiente, telefono_acudiente, fecha_ingreso, activo) FROM stdin;
1	12345678	Ana Pérez	\N	Juvenil Femenino	3001234567	María Gómez	3009876543	\N	t
2	99887766	Carlos Test Alumno	2010-05-14	Sub-16 Masculino	3101234567	Martha Test	3209876543	\N	t
3	11223344	Lucia Segura	2012-03-20	Sub-14 Femenino	3119876543	\N	\N	\N	t
\.


--
-- Data for Name: asistencias; Type: TABLE DATA; Schema: public; Owner: voley_admin
--

COPY public.asistencias (id, alumno_id, fecha, presente, observaciones) FROM stdin;
1	2	2026-11-15	t	Llegó puntual y con equipamiento completo.
\.


--
-- Data for Name: pagos; Type: TABLE DATA; Schema: public; Owner: voley_admin
--

COPY public.pagos (id, suscripcion_id, monto, fecha_pago, metodo_pago, referencia) FROM stdin;
1	1	150000.00	2026-11-15	Transferencia Bancaria	TRX-987654321
2	2	120000.00	2026-11-15	Efectivo	EFECTIVO-001
3	3	120000.00	2026-11-15	Efectivo	EFECTIVO-001
\.


--
-- Data for Name: planes; Type: TABLE DATA; Schema: public; Owner: voley_admin
--

COPY public.planes (id, nombre, precio, duracion_dias, descripcion, activo) FROM stdin;
1	Plan Trimestral Elite	150000.00	90	Acceso completo a entrenamientos de martes y jueves	t
\.


--
-- Data for Name: suscripciones; Type: TABLE DATA; Schema: public; Owner: voley_admin
--

COPY public.suscripciones (id, alumno_id, plan_id, fecha_inicio, fecha_fin, estado) FROM stdin;
1	2	1	2026-11-15	2027-02-13	activo
2	3	1	2026-11-15	2026-12-15	activo
3	3	1	2026-11-15	2026-12-15	activo
\.


--
-- Data for Name: usuarios; Type: TABLE DATA; Schema: public; Owner: voley_admin
--

COPY public.usuarios (id, username, email, hashed_password, rol, activo) FROM stdin;
1	admin_voley	admin@voley.com	$2b$12$k3iMxwjLabr6/2fHfLM2POSbB/ke2NHlM9UHACzK4vV02U9raa1/2	administrador	t
2	profesor_juan	juan@voley.com	$2b$12$x7w3S6aJBk5jSHS2pCUNg.Q76onNMPmkoWnnsgrZnRxyLhHuN34R6	entrenador	t
\.


--
-- Name: alumnos_id_seq; Type: SEQUENCE SET; Schema: public; Owner: voley_admin
--

SELECT pg_catalog.setval('public.alumnos_id_seq', 3, true);


--
-- Name: asistencias_id_seq; Type: SEQUENCE SET; Schema: public; Owner: voley_admin
--

SELECT pg_catalog.setval('public.asistencias_id_seq', 1, true);


--
-- Name: pagos_id_seq; Type: SEQUENCE SET; Schema: public; Owner: voley_admin
--

SELECT pg_catalog.setval('public.pagos_id_seq', 3, true);


--
-- Name: planes_id_seq; Type: SEQUENCE SET; Schema: public; Owner: voley_admin
--

SELECT pg_catalog.setval('public.planes_id_seq', 1, true);


--
-- Name: suscripciones_id_seq; Type: SEQUENCE SET; Schema: public; Owner: voley_admin
--

SELECT pg_catalog.setval('public.suscripciones_id_seq', 3, true);


--
-- Name: usuarios_id_seq; Type: SEQUENCE SET; Schema: public; Owner: voley_admin
--

SELECT pg_catalog.setval('public.usuarios_id_seq', 2, true);


--
-- Name: alumnos alumnos_documento_key; Type: CONSTRAINT; Schema: public; Owner: voley_admin
--

ALTER TABLE ONLY public.alumnos
    ADD CONSTRAINT alumnos_documento_key UNIQUE (documento);


--
-- Name: alumnos alumnos_pkey; Type: CONSTRAINT; Schema: public; Owner: voley_admin
--

ALTER TABLE ONLY public.alumnos
    ADD CONSTRAINT alumnos_pkey PRIMARY KEY (id);


--
-- Name: asistencias asistencias_pkey; Type: CONSTRAINT; Schema: public; Owner: voley_admin
--

ALTER TABLE ONLY public.asistencias
    ADD CONSTRAINT asistencias_pkey PRIMARY KEY (id);


--
-- Name: pagos pagos_pkey; Type: CONSTRAINT; Schema: public; Owner: voley_admin
--

ALTER TABLE ONLY public.pagos
    ADD CONSTRAINT pagos_pkey PRIMARY KEY (id);


--
-- Name: planes planes_pkey; Type: CONSTRAINT; Schema: public; Owner: voley_admin
--

ALTER TABLE ONLY public.planes
    ADD CONSTRAINT planes_pkey PRIMARY KEY (id);


--
-- Name: suscripciones suscripciones_pkey; Type: CONSTRAINT; Schema: public; Owner: voley_admin
--

ALTER TABLE ONLY public.suscripciones
    ADD CONSTRAINT suscripciones_pkey PRIMARY KEY (id);


--
-- Name: usuarios usuarios_email_key; Type: CONSTRAINT; Schema: public; Owner: voley_admin
--

ALTER TABLE ONLY public.usuarios
    ADD CONSTRAINT usuarios_email_key UNIQUE (email);


--
-- Name: usuarios usuarios_pkey; Type: CONSTRAINT; Schema: public; Owner: voley_admin
--

ALTER TABLE ONLY public.usuarios
    ADD CONSTRAINT usuarios_pkey PRIMARY KEY (id);


--
-- Name: usuarios usuarios_username_key; Type: CONSTRAINT; Schema: public; Owner: voley_admin
--

ALTER TABLE ONLY public.usuarios
    ADD CONSTRAINT usuarios_username_key UNIQUE (username);


--
-- Name: ix_alumnos_id; Type: INDEX; Schema: public; Owner: voley_admin
--

CREATE INDEX ix_alumnos_id ON public.alumnos USING btree (id);


--
-- Name: ix_asistencias_id; Type: INDEX; Schema: public; Owner: voley_admin
--

CREATE INDEX ix_asistencias_id ON public.asistencias USING btree (id);


--
-- Name: ix_pagos_id; Type: INDEX; Schema: public; Owner: voley_admin
--

CREATE INDEX ix_pagos_id ON public.pagos USING btree (id);


--
-- Name: ix_planes_id; Type: INDEX; Schema: public; Owner: voley_admin
--

CREATE INDEX ix_planes_id ON public.planes USING btree (id);


--
-- Name: ix_suscripciones_id; Type: INDEX; Schema: public; Owner: voley_admin
--

CREATE INDEX ix_suscripciones_id ON public.suscripciones USING btree (id);


--
-- Name: ix_usuarios_id; Type: INDEX; Schema: public; Owner: voley_admin
--

CREATE INDEX ix_usuarios_id ON public.usuarios USING btree (id);


--
-- Name: asistencias asistencias_alumno_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: voley_admin
--

ALTER TABLE ONLY public.asistencias
    ADD CONSTRAINT asistencias_alumno_id_fkey FOREIGN KEY (alumno_id) REFERENCES public.alumnos(id);


--
-- Name: pagos pagos_suscripcion_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: voley_admin
--

ALTER TABLE ONLY public.pagos
    ADD CONSTRAINT pagos_suscripcion_id_fkey FOREIGN KEY (suscripcion_id) REFERENCES public.suscripciones(id);


--
-- Name: suscripciones suscripciones_alumno_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: voley_admin
--

ALTER TABLE ONLY public.suscripciones
    ADD CONSTRAINT suscripciones_alumno_id_fkey FOREIGN KEY (alumno_id) REFERENCES public.alumnos(id);


--
-- Name: suscripciones suscripciones_plan_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: voley_admin
--

ALTER TABLE ONLY public.suscripciones
    ADD CONSTRAINT suscripciones_plan_id_fkey FOREIGN KEY (plan_id) REFERENCES public.planes(id);


--
-- PostgreSQL database dump complete
--

\unrestrict f4LSjwyb5vAc6gbEoPDUa1Ua87hD843HjKjoeArpYcDcSTQak7bbSvFk6krPYzI

