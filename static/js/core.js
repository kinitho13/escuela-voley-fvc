export const RUTAS = {
  al: '/alumnos/',
  pl: '/planes/',
  su: '/suscripciones/',
  pa: '/pagos/',
  as: '/asistencias/',
  ev: '/evaluaciones/',
};
export const CATS = [
  'Mini - Masculino',
  'Mini - Femenino',
  'Infantil - Masculino',
  'Infantil - Femenino',
  'Menores - Masculino',
  'Menores - Femenino',
  'Juvenil - Masculino',
  'Juvenil - Femenino',
  'Mayores - Masculino',
  'Mayores - Femenino',
];
export const EDITORES = ['administrador'];
export const SK = [
  ['recepcion', 'Velocidad y explosión'],
  ['voleo', 'Antebrazo y voleo'],
  ['saque', 'Agilidad y coordinación'],
  ['remate', 'Ataque y remate'],
  ['bloqueo', 'Bloqueo y defensa'],
  ['fisico', 'Posicionamiento táctico'],
];
export const METODOS = ['NEQUI', 'DAVIPLATA'];
export const NAV = [
  ['inicio', 'home', 'Inicio'],
  ['alumnos', 'users', 'Deportistas'],
  ['asistencia', 'check', 'Asistencia'],
  ['pagos', 'wallet', 'Pagos'],
  ['planes', 'tag', 'Planes'],
  ['reportes', 'chart', 'Reportes'],
];
export const NAV_ACCESOS = ['accesos', 'lock', 'Accesos'];
export const NAV_PAGO_MANUAL = ['configuracion-pago', 'settings', 'Config. pagos'];
export const NAV_CUENTA = ['cuenta', 'user', 'Mi cuenta'];
export const NAV_SESIONES = ['sesiones', 'calendar', 'Sesiones'];
export const NAV_HORAS = ['horas', 'calendar', 'Horas coaches'];
export const NAV_KITS = ['kits', 'tag', 'Kits y accesorios'];
export const NAV_FINANZAS = ['finanzas', 'wallet', 'Ingresos y gastos'];

const iconos = {
  home: '<path d="m3 10 9-7 9 7"/><path d="M5 9v12h14V9"/><path d="M9 21v-7h6v7"/>',
  edit: '<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L8 18l-4 1 1-4Z"/>',
  file: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z"/><path d="M14 2v6h6M8 13h8M8 17h8"/>',
  key: '<circle cx="8" cy="15" r="4"/><path d="m10.85 12.15 7-7 3 3-2 2-2-2-2 2 2 2-3 3"/>',
  trash: '<path d="M3 6h18M8 6V4h8v2m3 0-1 14H6L5 6"/><path d="M10 11v5m4-5v5"/>',
  users: '<path d="M16 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="10" cy="7" r="4"/><path d="M20 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/>',
  check: '<path d="m8 12 3 3 5-6"/><circle cx="12" cy="12" r="9"/>',
  wallet: '<rect x="3" y="6" width="18" height="15" rx="2"/><path d="M3 9h18"/><path d="M16 15h2"/><path d="M6 6V4a1 1 0 0 1 1-1h12"/>',
  tag: '<path d="M20.6 13.4 11 3.8A2 2 0 0 0 9.6 3H4a1 1 0 0 0-1 1v5.6a2 2 0 0 0 .6 1.4l9.6 9.6a2 2 0 0 0 2.8 0l4.6-4.4a2 2 0 0 0 0-2.8Z"/><circle cx="7.5" cy="7.5" r=".7"/>',
  chart: '<path d="M3 3v18h18"/><path d="m7 14 4-4 4 3 6-7"/>',
  lock: '<rect x="4" y="10" width="16" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/><path d="M12 14v3"/>',
  settings: '<circle cx="12" cy="12" r="3"/><path d="m19.4 15 .1.1 1.4 1.1-1.4 2.4-1.7-.7a8 8 0 0 1-1.6.9l-.3 1.8h-2.8l-.3-1.8a8 8 0 0 1-1.6-.9l-1.7.7-1.4-2.4 1.4-1.1a7 7 0 0 1 0-1.9l-1.4-1.1 1.4-2.4 1.7.7a8 8 0 0 1 1.6-.9l.3-1.8h2.8l.3 1.8a8 8 0 0 1 1.6.9l1.7-.7 1.4 2.4-1.4 1.1a7 7 0 0 1-.1 1.8Z"/>',
  user: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
  calendar: '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M16 3v4M8 3v4M3 10h18"/>',
  bell: '<path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9"/><path d="M10 21h4"/>',
  logout: '<path d="M10 17l5-5-5-5"/><path d="M15 12H3"/><path d="M12 3h6a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-6"/>',
};

export const icon = (name, size = 18) =>
  `<svg class="icon" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${iconos[name] || ''}</svg>`;

export const S = {
  al: [],
  pl: [],
  su: [],
  pa: [],
  as: [],
  ev: [],
  medidas: [],
  sesiones: [],
  usuarios: [],
  horarios_coach: [],
  horas_trabajadas: [],
  resumen_horas: null,
  kits: [],
  mis_kits: [],
  solicitudes_kit: [],
  seguimiento_kit: [],
  movimientos_financieros: [],
  resumen_financiero: null,
  obligaciones: [],
  solicitudes_pago: [],
  configuracion_pago: { numero_pago: '3143449998' },
  mis_solicitudes_pago: [],
  mis_pagos: [],
  me: {},
  demo: false,
  error: '',
};
export const esc = x =>
  String(x).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
export const g = (o, ...k) => {
  for (const x of k) if (o && o[x] != null) return typeof o[x] === 'string' ? esc(o[x]) : o[x];
  return '';
};
export const hoy = () => new Date(Date.now() - new Date().getTimezoneOffset() * 6e4).toISOString().slice(0, 10);
export const add = (d, n) => {
  const x = new Date(d + 'T12:00:00');
  x.setDate(x.getDate() + +n);
  return x.toISOString().slice(0, 10);
};
export const $$ = n => '$ ' + Number(n || 0).toLocaleString('es');
const lista = a => (Array.isArray(a) ? a : (a && (a.items || a.data)) || []);
const JWT = /eyJ[\w-]+\.[\w-]+\.[\w-]+/;

function tokKey() {
  for (const st of [localStorage, sessionStorage]) {
    for (let i = 0; i < st.length; i++) {
      const m = String(st.getItem(st.key(i))).match(JWT);
      if (m) return [st, st.key(i), m[0]];
    }
  }
  return null;
}

export const tok = () => (tokKey() || [])[2] || '';
export const actualizarToken = valor => {
  const actual = tokKey();
  (actual?.[0] || localStorage).setItem(actual?.[1] || 'token', valor);
};
export const salir = () => {
  const k = tokKey();
  if (k) k[0].removeItem(k[1]);
  location = '/login';
};
export const w = () => {
  if (S.demo) throw new Error('Estás en modo demostración: no se guarda nada.');
};

let requestsInFlight = 0;
let loadingTimer;

export async function api(p, m = 'GET', b) {
  const progress = typeof document === 'undefined'
    ? null
    : document.getElementById('loading-progress');
  requestsInFlight++;
  if (requestsInFlight === 1 && progress) {
    clearTimeout(loadingTimer);
    loadingTimer = setTimeout(() => progress.classList.add('is-active'), 120);
  }
  try {
    const r = await fetch(p, {
      method: m,
      headers: { 'Content-Type': 'application/json', ...(tok() ? { Authorization: 'Bearer ' + tok() } : {}) },
      body: b ? JSON.stringify(b) : undefined,
    });
    if (r.status === 401) {
      location = '/login';
      throw 0;
    }
    if (!r.ok) {
      const j = await r.json().catch(() => ({}));
      throw new Error(
        typeof j.detail === 'string'
          ? j.detail
          : Array.isArray(j.detail)
            ? j.detail.map(d => d.msg + ' (' + (d.loc || []).slice(1).join('.') + ')').join('; ')
            : 'Error ' + r.status,
      );
    }
    return r.status === 204 ? null : r.json();
  } finally {
    requestsInFlight--;
    if (!requestsInFlight && progress) {
      clearTimeout(loadingTimer);
      progress.classList.remove('is-active');
    }
  }
}

async function todo(k) {
  const out = [];
  for (let sk = 0; sk < 20000; sk += 500) {
    const pg = lista(await api(RUTAS[k] + '?skip=' + sk + '&limit=500'));
    out.push(...pg);
    if (pg.length < 500) break;
  }
  return out;
}

function demo() {
  const h = hoy();
  const alumnos = [
    ['Valentina Rojas', 'Fundamentación - Femenino', '3001112233'],
    ['Camila Pérez', 'Iniciación', '3004445566'],
    ['Mateo Gómez', 'Fundamentación - Masculino', '3007778899'],
    ['Sofía Díaz', 'Master', '3002223344'],
  ];
  const su = (id, al, pl, i, f, e, ep, tp, sp) => ({
    id,
    alumno_id: al,
    plan_id: pl,
    fecha_inicio: add(h, i),
    fecha_fin: add(h, f),
    estado: e,
    estado_pago: ep,
    total_pagado: tp,
    saldo_pendiente: sp,
  });
  return {
    al: alumnos.map((a, i) => ({
      id: i + 1,
      documento: '100' + i,
      nombre_completo: a[0],
      categoria: a[1],
      telefono_acudiente: a[2],
      activo: true,
    })),
    pl: [
      { id: 1, nombre: 'Mensual 2 días', precio: '80000.00', duracion_dias: 30 },
      { id: 2, nombre: 'Mensual 3 días', precio: '110000.00', duracion_dias: 30 },
    ],
    su: [
      su(1, 1, 1, -10, 20, 'Activa', 'Pagada', '80000.00', '0.00'),
      su(2, 2, 2, -27, 3, 'Activa', 'Abono', '60000.00', '50000.00'),
      su(3, 3, 1, -45, -15, 'Vencida', 'Pagada', '80000.00', '0.00'),
    ],
    pa: [
      { id: 1, suscripcion_id: 1, monto: '80000.00', metodo_pago: 'NEQUI', fecha_pago: h },
      { id: 2, suscripcion_id: 2, monto: '60000.00', metodo_pago: 'Transferencia', fecha_pago: h },
      { id: 3, suscripcion_id: 3, monto: '80000.00', metodo_pago: 'DAVIPLATA', fecha_pago: add(h, -45) },
    ],
    as: [1, 2, 3, 4].map(i => ({ alumno_id: i, fecha: h, presente: i !== 3 })),
    me: { username: 'admin', rol: 'administrador' },
    ev: [1, 2, 3, 4].flatMap(i =>
      [-60, -30, 0].map((d, j) => ({
        id: i * 10 + j,
        alumno_id: i,
        fecha: add(h, d),
        ...Object.fromEntries(SK.map(([k], n) => [k, 3 + ((i + n) % 3) + j])),
      })),
    ),
  };
}

export async function load() {
  try {
    S.me = await api('/auth/me');
    const bienvenida = document.getElementById('loading-welcome');
    if (bienvenida && S.me.username) {
      bienvenida.textContent = `¡Bienvenido, ${S.me.username}!`;
    }
  } catch (e) {
    if (e === 0) return;
    S.demo = true;
    Object.assign(S, demo());
    return;
  }

  try {
    const rol = S.me.rol;
    const portal = ['alumno', 'acudiente'].includes(rol);
    const finanzas = ['administrador', 'colaborador'].includes(rol);
    const hoyFecha = new Date(Date.now() - new Date().getTimezoneOffset() * 60000);
    const lunesSemana = new Date(hoyFecha);
    lunesSemana.setDate(lunesSemana.getDate() - ((lunesSemana.getDay() + 6) % 7));
    const domingoSemana = new Date(lunesSemana);
    domingoSemana.setDate(domingoSemana.getDate() + 6);
    const fechaIso = fecha => fecha.toISOString().slice(0, 10);
    const rangoHoras = `?desde=${fechaIso(lunesSemana)}&hasta=${fechaIso(domingoSemana)}`;

    S.al = await todo('al');
    S.as = await todo('as');
    S.pl = finanzas ? lista(await api(RUTAS.pl)) : [];
    S.su = finanzas ? lista(await api(RUTAS.su)) : [];
    S.pa = finanzas ? lista(await api(RUTAS.pa)) : [];
    S.configuracion_pago = finanzas
      ? await api('/pagos/configuracion')
      : portal ? await api('/portal/configuracion-pago') : null;
    S.usuarios = rol === 'administrador' ? lista(await api('/usuarios/')) : [];
    S.kits = lista(await api('/kits/'));
    S.solicitudes_kit = rol === 'administrador' ? lista(await api('/kits/solicitudes')) : [];
    S.seguimiento_kit = rol === 'administrador'
      ? lista(await api('/kits/solicitudes?estado=Aprobada'))
      : [];
    S.mis_kits = portal ? lista(await api('/kits/mis-solicitudes')) : [];
    S.movimientos_financieros = rol === 'administrador' ? lista(await api('/finanzas/movimientos')) : [];
    S.resumen_financiero = rol === 'administrador' ? await api('/finanzas/resumen') : null;
    S.obligaciones = portal ? lista(await api('/portal/mis-obligaciones')) : [];
    S.solicitudes_pago = rol === 'administrador' ? lista(await api('/pagos/solicitudes')) : [];
    S.mis_solicitudes_pago = portal ? lista(await api('/portal/mis-solicitudes-pago')) : [];
    S.mis_pagos = portal ? lista(await api('/portal/mis-pagos')) : [];
    S.ev = await todo('ev');
    S.medidas = lista(await api('/evaluaciones/antropometricas'));
    S.sesiones = lista(await api('/sesiones/'));
    if (['administrador', 'entrenador'].includes(rol)) {
      S.horarios_coach = lista(await api('/horas-coach/horarios'));
      S.horas_trabajadas = lista(await api('/horas-coach/trabajos' + rangoHoras));
      S.resumen_horas = await api('/horas-coach/resumen' + rangoHoras);
    } else {
      S.horarios_coach = [];
      S.horas_trabajadas = [];
      S.resumen_horas = null;
    }
    if (portal || rol === 'entrenador') {
      S.pl = [];
      S.su = [];
      S.pa = [];
    }
    S.demo = false;
    S.error = '';
  } catch (e) {
    if (e === 0) return;
    S.error = 'No se pudieron cargar los datos: ' + e.message;
  }
}

export async function post(k, b, nl) {
  b = Object.fromEntries(Object.entries(b).filter(([, v]) => v !== '' && v !== undefined));
  w();
  const o = await api(RUTAS[k], 'POST', b);
  if (!nl) await load();
  return o;
}
