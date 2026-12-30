import {
  $$,
  add,
  api,
  CATS,
  EDITORES,
  esc,
  g,
  hoy,
  icon,
  actualizarToken,
  load,
  METODOS,
  NAV,
  NAV_ACCESOS,
  NAV_CUENTA,
  NAV_FINANZAS,
  NAV_HORAS,
  NAV_KITS,
  NAV_PAGO_MANUAL,
  NAV_SESIONES,
  post,
  RUTAS,
  S,
  salir,
  SK,
  tok,
  w,
} from './core.js?v=20261228-2';

const cats=()=>[...new Set([...CATS,...S.al.map(a=>g(a,'categoria')).filter(Boolean)])];
const TIPOS_DOCUMENTO_DEPORTISTA=[
  'Documento de identidad',
  'Registro civil',
  'Certificado médico',
  'Afiliación a salud/EPS',
  'Autorización del acudiente',
  'Otros documentos',
];
const $=s=>document.querySelector(s);
const rolNombre=rol=>({administrador:'Administrador',entrenador:'Coach',colaborador:'Colaborador',alumno:'Deportista',acudiente:'Acudiente'}[rol]||rol);
const filtros={
  alumnos:{texto:'',categoria:'',estado:''},
  accesos:{texto:'',rol:'',estado:''},
  pagos:{texto:'',metodo:'',desde:'',hasta:''},
};
const evaluacionPorAlumno=new Map();
const asistenciasExpandido=new Set();
const vistaApp={
  pestañas:{kits:'catalogo',finanzas:'resumen',accesos:'todos',reportes:'consolidado'},
  notificacionesAbiertas:false,
  menuMovilAbierto:false,
  menuEscritorioExpandido:false,
};
const TEMAS=['auto','light','dark'];
const ETIQUETAS_TEMA={auto:'Automático',light:'Claro',dark:'Oscuro'};
const ICONOS_TEMA={
  auto:'<rect x="3" y="4" width="18" height="13" rx="2"/><path d="M8 21h8m-4-4v4"/>',
  light:'<circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M4.93 4.93l1.42 1.42m11.3 11.3 1.42 1.42M2 12h2m16 0h2M4.93 19.07l1.42-1.42m11.3-11.3 1.42-1.42"/>',
  dark:'<path d="M20.9 13A9 9 0 0 1 11 3.1 9 9 0 1 0 20.9 13Z"/>',
};
let temaActual='light';
let temporizadorMenuEscritorio;
function sincronizarTema(){
  const etiqueta=ETIQUETAS_TEMA[temaActual];
  document.querySelectorAll('[data-theme-toggle]').forEach(boton=>{
    const svg=boton.querySelector('svg');
    if(svg)svg.innerHTML=ICONOS_TEMA[temaActual];
    boton.setAttribute('aria-label',`Tema actual: ${etiqueta}. Cambiar tema`);
    boton.title=`Tema actual: ${etiqueta}. Haz clic para cambiar`;
    const texto=boton.querySelector('.theme-label');
    if(texto)texto.textContent=`Tema: ${etiqueta}`;
  });
}
function cargarTema(){
  try{
    const preferido=localStorage.getItem('fvc-theme');
    if(TEMAS.includes(preferido))temaActual=preferido;
  }catch(error){
    console.warn('No se pudo cargar la preferencia de tema.',error);
  }
  document.documentElement.dataset.theme=temaActual;
  sincronizarTema();
}
function cambiarTema(){
  temaActual=TEMAS[(TEMAS.indexOf(temaActual)+1)%TEMAS.length];
  document.documentElement.dataset.theme=temaActual;
  try{
    localStorage.setItem('fvc-theme',temaActual);
  }catch(error){
    console.warn('No se pudo guardar la preferencia de tema.',error);
  }
  sincronizarTema();
}
cargarTema();
function botonTema(){
  const etiqueta=ETIQUETAS_TEMA[temaActual];
  return`<button type="button" class="theme-toggle theme-toggle-sidebar" data-theme-toggle aria-label="Tema actual: ${etiqueta}. Cambiar tema" title="Tema actual: ${etiqueta}. Haz clic para cambiar"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONOS_TEMA[temaActual]}</svg><span class="theme-label">Tema: ${etiqueta}</span></button>`;
}
const opcionesPestanas={
  kits:[['catalogo','Catálogo'],['solicitudes','Compras pendientes'],['seguimiento','Seguimiento'],['mis-compras','Mis compras']],
  finanzas:[['resumen','Resumen'],['ingresos','Ingresos'],['gastos','Gastos']],
  accesos:[['todos','Todos'],['entrenador','Coaches'],['alumno','Deportistas'],['acudiente','Acudientes']],
  reportes:[['consolidado','Consolidado'],['individual','Individual']],
};
function seleccionarPestana(modulo,pestana){
  if(!opcionesPestanas[modulo]?.some(([id])=>id===pestana))return;
  vistaApp.pestañas[modulo]=pestana;
  render();
}
function pestanasModulo(modulo,opciones=opcionesPestanas[modulo]){
  const activa=vistaApp.pestañas[modulo];
  return`<div class="module-tabs" role="tablist" aria-label="Secciones del módulo">${opciones.map(([id,label])=>`<button type="button" role="tab" aria-selected="${id===activa}" onclick="seleccionarPestana('${modulo}','${id}')">${label}</button>`).join('')}</div>`;
}
function cambiarFiltro(grupo,campo,valor){
  filtros[grupo][campo]=valor;
  const activo=document.activeElement;
  const id=activo?.id;
  const posicion=typeof activo?.selectionStart==='number'?activo.selectionStart:null;
  render();
  const control=id&&$('#'+id);
  if(control){
    control.focus();
    if(posicion!==null)control.setSelectionRange(posicion,posicion);
  }
}
function limpiarFiltros(grupo){
  Object.keys(filtros[grupo]).forEach(campo=>filtros[grupo][campo]='');
  render();
}
const coincide=(texto,...valores)=>!texto||valores.some(valor=>String(valor??'').toLocaleLowerCase().includes(texto.toLocaleLowerCase()));
const opcionesFiltro=(items,actual)=>items.map(([valor,etiqueta])=>`<option value="${esc(valor)}" ${valor===actual?'selected':''}>${esc(etiqueta)}</option>`).join('');
function seleccionarEvaluacion(alumnoId,evaluacionId){
  evaluacionPorAlumno.set(alumnoId,Number(evaluacionId));
  render();
}
function toggleAsistenciaPortal(alumnoId){
  if(asistenciasExpandido.has(alumnoId))asistenciasExpandido.delete(alumnoId);
  else asistenciasExpandido.add(alumnoId);
  render();
  document.querySelector(`#asistencia-detalle-${alumnoId}`)?.scrollIntoView({
    block:'nearest',
    behavior:'smooth',
  });
}
const fechaCorta=valor=>{
  if(!valor)return'—';
  const fecha=new Date(`${valor}T12:00:00`);
  return Number.isNaN(fecha.getTime())?String(valor):new Intl.DateTimeFormat('es-CO',{
    day:'numeric',month:'long',year:'numeric',
  }).format(fecha);
};

/* ---- lógica de alumnos y pagos ---- */
const nom=a=>g(a,'nombre_completo')||(g(a,'nombre')+' '+g(a,'apellido'));
const datosPendientesAlumno=a=>[
  [!g(a,'documento'),'Documento'],
  [!g(a,'fecha_nacimiento'),'Fecha de nacimiento'],
  [!g(a,'sexo'),'Sexo'],
  [!g(a,'categoria')||g(a,'categoria')==='Sin categoría','Categoría'],
  [!g(a,'telefono'),'Teléfono del deportista'],
  [!g(a,'nombre_acudiente'),'Nombre del acudiente'],
  [!g(a,'telefono_acudiente'),'Teléfono del acudiente'],
].filter(([falta])=>falta).map(([,campo])=>campo);
const iniciales=a=>{
  const partes=nom(a).trim().split(/\s+/).filter(Boolean);
  return ((partes[0]?.[0]||'?')+(partes[1]?.[0]||'')).toUpperCase();
};
const avatar=a=>{
  const url=g(a,'avatar_url');
  return url
    ?`<span class="athlete-avatar"><img data-avatar-url="${esc(url)}" alt="${esc(nom(a))}" hidden><span class="avatar-fallback" aria-hidden="true">${esc(iniciales(a))}</span></span>`
    :`<span class="athlete-avatar athlete-avatar-fallback">${esc(iniciales(a))}</span>`;
};
async function cargarAvatarPrivado(img){
  if(img.dataset.avatarLoaded||!tok())return;
  const url=new URL(img.dataset.avatarUrl,location.origin);
  if(url.origin!==location.origin||!url.pathname.startsWith('/alumnos/'))return;
  img.dataset.avatarLoaded='true';
  try{
    const respuesta=await fetch(url,{headers:{Authorization:'Bearer '+tok()},cache:'no-store'});
    if(respuesta.status===401){salir();return}
    if(!respuesta.ok)throw new Error('HTTP '+respuesta.status);
    const imagen=await respuesta.blob();
    if(!imagen.type.startsWith('image/'))throw new Error('La respuesta no es una imagen.');
    if(!img.isConnected)return;
    img.dataset.objectUrl=URL.createObjectURL(imagen);
    img.src=img.dataset.objectUrl;
    img.hidden=false;
    img.parentElement.classList.add('has-avatar');
  }catch(error){
    console.warn('No se pudo cargar un avatar privado.',error);
  }
}
async function cargarImagenKitPrivada(img){
  if(img.dataset.productImageLoaded||!tok())return;
  const url=new URL(img.dataset.productImageUrl,location.origin);
  if(url.origin!==location.origin||!url.pathname.startsWith('/kits/productos/'))return;
  img.dataset.productImageLoaded='true';
  try{
    const respuesta=await fetch(url,{headers:{Authorization:'Bearer '+tok()},cache:'no-store'});
    if(respuesta.status===401){salir();return}
    if(!respuesta.ok)throw new Error('HTTP '+respuesta.status);
    const imagen=await respuesta.blob();
    if(!imagen.type.startsWith('image/'))throw new Error('La respuesta no es una imagen.');
    if(!img.isConnected)return;
    img.dataset.objectUrl=URL.createObjectURL(imagen);
    img.src=img.dataset.objectUrl;
    img.hidden=false;
    img.parentElement.classList.add('loaded');
  }catch(error){
    console.warn('No se pudo cargar la imagen del producto.',error);
  }
}
function liberarImagenPrivada(elemento){
  if(!(elemento instanceof Element))return;
  const imagenes=[
    ...(elemento.matches('img[data-object-url]')?[elemento]:[]),
    ...elemento.querySelectorAll('img[data-object-url]'),
  ];
  for(const img of imagenes){
    if(img.dataset.objectUrl)URL.revokeObjectURL(img.dataset.objectUrl);
  }
}
new MutationObserver(cambios=>{
  for(const cambio of cambios){
    cambio.removedNodes.forEach(liberarImagenPrivada);
    for(const nodo of cambio.addedNodes){
      if(!(nodo instanceof Element))continue;
      if(nodo.matches('img[data-avatar-url]'))cargarAvatarPrivado(nodo);
      if(nodo.matches('img[data-product-image-url]'))cargarImagenKitPrivada(nodo);
      nodo.querySelectorAll('img[data-avatar-url]').forEach(cargarAvatarPrivado);
      nodo.querySelectorAll('img[data-product-image-url]').forEach(cargarImagenKitPrivada);
    }
  }
}).observe(document.body,{childList:true,subtree:true});
const act=a=>a.activo!==false;
const alDe=p=>g(S.su.find(s=>s.id==p.suscripcion_id),'alumno_id');
const mes=p=>String(g(p,'fecha_pago')).slice(0,7);
const monto=p=>+g(p,'monto')||0;
const ultSu=id=>S.su.filter(s=>s.alumno_id==id).sort((a,b)=>String(a.fecha_fin).localeCompare(String(b.fecha_fin))).pop();
const dias=f=>Math.round((new Date(f+'T12:00')-new Date(hoy()+'T12:00'))/864e5);
function estadoSuscripcion(s){
  const f=String(s.fecha_fin),d=dias(f),sp=+s.saldo_pendiente||0;
  if(s.estado_pago=='Cortesía')return['Cortesía','ok','Membresía de cortesía'];
  if(d<0)return['Vencida','e','Venció el '+f];
  if(sp>0)return[s.estado_pago=='Abono'?'Abono':'Pendiente','w','Debe '+$$(sp)+' · vence el '+f];
  return d<=5?['Por vencer','w','Vence el '+f]:['Al día','ok','Pagado hasta el '+f];
}
function est(a){
  const membresias=S.su.filter(s=>s.alumno_id==a.id);
  if(!membresias.length)return['Sin membresía','e','Aún no tiene membresía'];
  const prioridad={Vencida:5,Pendiente:4,Abono:4,'Por vencer':3,'Al día':2,Cortesía:1};
  return membresias.map(s=>estadoSuscripcion(s)).sort(
    (x,y)=>(prioridad[y[0]]||0)-(prioridad[x[0]]||0),
  )[0];
}
const puedeCobrarMembresia=s=>s.estado_pago!=='Cortesía'&&(s.estado==='Vencida'||Number(s.saldo_pendiente)>0);
const puedeCobrarAlumno=id=>{
  const membresias=S.su.filter(s=>s.alumno_id==id);
  return !membresias.length||membresias.some(puedeCobrarMembresia);
};
const porCobrar=()=>S.al.filter(act).flatMap(a=>{
  const membresias=S.su.filter(s=>s.alumno_id==a.id);
  if(!membresias.length)return[{a,s:null,e:est(a)}];
  return membresias.map(s=>({a,s,e:estadoSuscripcion(s)})).filter(item=>puedeCobrarMembresia(item.s));
});
const wa=a=>'https://wa.me/'+String(g(a,'telefono_acudiente','telefono')).replace(/\D/g,'')+'?text='+encodeURIComponent('Hola, te escribimos de la escuela FVC: la mensualidad de '+nom(a)+' está pendiente. ¡Gracias!');
const pctAs=l=>l.length?Math.round(100*l.filter(x=>x.presente!==false).length/l.length):0;
const bar=(l,v,t)=>`<div style="margin:10px 0"><div class="r" style="border:0;padding:0"><span>${l}</span><b>${t}</b></div><div class="bar"><i style="width:${v}%"></i></div></div>`;

/* ---- formularios en ventana ---- */
function F(t,fs,cb){
  const d=$('#d');
  d.innerHTML=`<form><h3>${t}</h3>${fs.map(f=>`<label>${f.l}${f.o?`<select name="${f.n}">${f.o.map(o=>`<option value="${o[0]}" ${o[0]==f.v?'selected':''}>${o[1]}</option>`).join('')}</select>`:`<input name="${f.n}" type="${f.t||'text'}" value="${esc(f.v??'')}" ${f.x||''} ${f.r===0?'':'required'}>`}</label>`).join('')}<div class="f"><button class="btn sec" value="x" formnovalidate>Cancelar</button><button class="btn" value="ok">Guardar</button></div></form>`;
  d.showModal();
  d.querySelector('form').onsubmit=async e=>{
    e.preventDefault();if(e.submitter.value!='ok')return d.close();
    try{await cb(Object.fromEntries(new FormData(e.target)));d.close();render()}catch(x){alert('No se pudo guardar: '+x.message)}
  };
  return d;
}
const opts=(l,f)=>l.map(x=>[x.id,f(x)]);
const catSel=(actual='')=>[...new Set([
  ...(actual&&!CATS.includes(actual)?[actual]:[]),
  ...CATS,
])].map(c=>[c,c]);
const fechaSesion=valor=>new Intl.DateTimeFormat('es-CO',{
  weekday:'short',day:'numeric',month:'short',year:'numeric',hour:'numeric',minute:'2-digit',
}).format(new Date(valor));
const proximaSesion=categoria=>S.sesiones
  .filter(item=>item.categoria===categoria&&new Date(item.fecha_hora)>=new Date())
  .sort((a,b)=>new Date(a.fecha_hora)-new Date(b.fecha_hora))[0];

function nuevoAlumno(){F('Nuevo deportista',[{n:'documento',l:'Documento (opcional)',r:0},{n:'nombre_completo',l:'Nombre completo'},{n:'fecha_nacimiento',l:'Fecha de nacimiento',t:'date',r:0},{n:'sexo',l:'Sexo',o:[['Masculino','Masculino'],['Femenino','Femenino']]},{n:'nombre_acudiente',l:'Nombre del acudiente',r:0},{n:'telefono_acudiente',l:'WhatsApp del acudiente',t:'tel',r:0},{n:'telefono',l:'Teléfono del deportista',t:'tel',r:0}],v=>post('al',{...v,documento:v.documento.trim()||null,activo:true}))}
const fechaHoraLocal=fecha=>{
  if(!fecha)return'';
  const local=new Date(fecha);
  local.setMinutes(local.getMinutes()-local.getTimezoneOffset());
  return local.toISOString().slice(0,16);
};
function guardarSesion(datos,id){
  w();
  return api(id?`/sesiones/${id}`:'/sesiones/',id?'PUT':'POST',datos)
    .then(async()=>{await load();render()});
}
function nuevaSesion(){
  const ahora=new Date();
  const valor=new Date(ahora.getTime()-ahora.getTimezoneOffset()*60000).toISOString().slice(0,16);
  const fechaInicio=valor.slice(0,10);
  const hora=valor.slice(11,16);
  const coaches=(S.usuarios||[]).filter(usuario=>usuario.rol==='entrenador'&&usuario.activo);
  const campoCoach=S.me.rol==='entrenador'
    ?`<p class="sub">Coach encargado: <b>${esc(S.me.username)}</b>. Las sesiones se asignarán a tu cuenta.</p>`
    :`<label>Coach encargado<select name="coach_id"><option value="">Sin asignar</option>${coaches.map(coach=>`<option value="${coach.id}">${esc(coach.username)}</option>`).join('')}</select></label>`;
  const d=$('#d');
  d.innerHTML=`<form id="form-sesiones-masivas"><h3>Programar sesiones</h3>
    <fieldset><legend>Categorías</legend><div class="check-list">
      ${catSel().map(([value,label])=>`<label class="check-option"><input type="checkbox" name="categorias" value="${esc(value)}"><span>${esc(label)}</span></label>`).join('')}
    </div></fieldset>
    <label>Desde<input name="fecha_inicio" type="date" value="${fechaInicio}" required></label>
    <label>Hasta<input name="fecha_fin" type="date" value="${fechaInicio}" required></label>
    <label>Hora<input name="hora" type="time" value="${hora}" required></label>
    <label>Duración de cada sesión (minutos)<input name="duracion_minutos" type="number" min="15" max="600" step="15" value="60" required></label>
    <fieldset><legend>Días de la semana</legend><div class="check-list">
      ${[['0','Lunes'],['1','Martes'],['2','Miércoles'],['3','Jueves'],['4','Viernes'],['5','Sábado'],['6','Domingo']].map(([value,label])=>`<label class="check-option"><input type="checkbox" name="dias_semana" value="${value}"><span>${label}</span></label>`).join('')}
    </div></fieldset>
    ${campoCoach}
    <label>Información adicional<input name="descripcion" maxlength="255"></label>
    <div class="f"><button class="btn sec" value="x" formnovalidate>Cancelar</button><button class="btn" value="ok">Crear sesiones</button></div>
  </form>`;
  d.showModal();
  d.querySelector('form').onsubmit=async e=>{
    e.preventDefault();
    if(e.submitter.value!='ok')return d.close();
    const data=new FormData(e.target);
    const categorias=[...d.querySelectorAll('[name="categorias"]:checked')].map(input=>input.value);
    const dias=[...d.querySelectorAll('[name="dias_semana"]:checked')].map(input=>Number(input.value));
    if(!categorias.length){alert('Selecciona al menos una categoría.');return;}
    if(!dias.length){alert('Selecciona al menos un día de la semana.');return;}
    try{
      w();
      await api('/sesiones/masivas','POST',{
        categorias,
        fecha_inicio:data.get('fecha_inicio'),
        fecha_fin:data.get('fecha_fin'),
        hora:data.get('hora'),
        duracion_minutos:Number(data.get('duracion_minutos')),
        dias_semana:dias,
        descripcion:data.get('descripcion'),
        coach_id:S.me.rol==='entrenador'
          ?S.me.id
          :data.get('coach_id')?Number(data.get('coach_id')):null,
      });
      await load();
      d.close();
      render();
    }catch(error){alert('No se pudieron crear las sesiones: '+error.message)}
  };
}
function editarNumeroPago(){
  F('Editar número receptor',[{
    n:'numero_pago',
    l:'Número móvil NEQUI / DAVIPLATA (10 dígitos, comienza por 3)',
    t:'tel',
    v:numeroPago(),
    x:'inputmode="numeric" maxlength="10" pattern="3[0-9]{9}"',
  }],async valores=>{
    await api('/pagos/configuracion/numero','PUT',{
      numero_pago:valores.numero_pago.trim(),
    });
    await load();
  });
}
function editarSesion(id){
  const sesion=S.sesiones.find(item=>item.id===id);
  if(!sesion)return;
  const coaches=(S.usuarios||[]).filter(usuario=>usuario.rol==='entrenador'&&usuario.activo);
  F('Editar sesión',[{n:'categoria',l:'Categoría',o:catSel(sesion.categoria),v:sesion.categoria},{n:'fecha_hora',l:'Fecha y hora',t:'datetime-local',v:fechaHoraLocal(sesion.fecha_hora)},{n:'duracion_minutos',l:'Duración (minutos)',t:'number',v:sesion.duracion_minutos||60,x:'min=15 max=600 step=15'},{n:'coach_id',l:'Coach encargado',o:[['','Sin asignar'],...coaches.map(coach=>[String(coach.id),coach.username])],v:String(sesion.coach_id||'')},{n:'descripcion',l:'Información adicional',r:0,v:sesion.descripcion}],datos=>guardarSesion({...datos,duracion_minutos:Number(datos.duracion_minutos),coach_id:datos.coach_id?Number(datos.coach_id):null},id));
}
async function eliminarSesion(id){
  if(!confirm('¿Eliminar esta sesión programada?'))return;
  try{w();await api(`/sesiones/${id}`,'DELETE');await load();render()}
  catch(error){alert('No se pudo eliminar la sesión: '+error.message)}
}
async function descargarPlantillaDeportistas(){
  try{
    const response=await fetch('/alumnos/plantilla-excel',{headers:tok()?{Authorization:'Bearer '+tok()}:{}})
    if(!response.ok){
      const body=await response.json().catch(()=>({}))
      throw new Error(body.detail||'Error '+response.status)
    }
    const url=URL.createObjectURL(await response.blob())
    const link=document.createElement('a')
    link.href=url
    link.download='plantilla_deportistas.xlsx'
    document.body.append(link)
    link.click()
    link.remove()
    setTimeout(()=>URL.revokeObjectURL(url),1000)
  }catch(error){
    alert('No se pudo descargar la plantilla: '+error.message)
  }
}
async function gestionarRestriccionesAcceso(){
  const d=$('#d')
  const dibujar=restricciones=>{
    d.innerHTML=`<form id="form-restricciones-acceso"><h3>Restricciones de acceso</h3>
      <p class="account-description">La restricción se identifica por documento. Impide crear accesos al deportista y a acudientes para esa ficha; si ya existían, desactiva la cuenta directa del deportista y la desvincula de los acudientes. No se eliminan la ficha ni sus datos.</p>
      <label>Documento de identidad<input name="documento" required maxlength="50" autocomplete="off"></label>
      <p id="restriccion-error" class="form-message" role="alert"></p>
      <button class="btn" type="submit">Restringir y revocar accesos</button>
      <h4>Documentos restringidos (${restricciones.length})</h4>
      ${restricciones.length?restricciones.map(item=>`<div class="r"><b>${esc(item.documento)}</b><button class="btn sec" type="button" data-documento="${esc(item.documento)}">Retirar restricción</button></div>`).join(''):'<p class="empty">No hay documentos restringidos.</p>'}
      <p class="sub">Retirar una restricción no reactiva cuentas ni vuelve a vincular fichas automáticamente; la administración puede hacerlo después si corresponde.</p>
      <div class="f"><button class="btn sec" type="button" id="cerrar-restricciones">Cerrar</button></div>
    </form>`
    d.querySelector('#cerrar-restricciones').onclick=()=>d.close()
    d.querySelectorAll('[data-documento]').forEach(button=>{
      button.onclick=async()=>{
        const documento=button.dataset.documento
        if(!confirm(`¿Retirar la restricción del documento ${documento}?`))return
        try{
          w()
          await api(`/alumnos/restricciones-acceso/${encodeURIComponent(documento)}`,'DELETE')
          await load()
          dibujar(await api('/alumnos/restricciones-acceso'))
        }catch(error){
          d.querySelector('#restriccion-error').textContent='No se pudo retirar la restricción: '+error.message
        }
      }
    })
    d.querySelector('#form-restricciones-acceso').onsubmit=async event=>{
      event.preventDefault()
      const error=d.querySelector('#restriccion-error')
      const documento=new FormData(event.currentTarget).get('documento').trim()
      try{
        w()
        await api('/alumnos/restricciones-acceso','POST',{documento})
        await load()
        dibujar(await api('/alumnos/restricciones-acceso'))
        alert('Restricción aplicada. El deportista no podrá iniciar sesión y los acudientes ya no tendrán acceso a esa ficha.')
      }catch(errorRestriccion){
        error.textContent='No se pudo aplicar la restricción: '+errorRestriccion.message
      }
    }
  }
  try{
    dibujar(await api('/alumnos/restricciones-acceso'))
    d.showModal()
  }catch(error){
    alert('No se pudieron consultar las restricciones: '+error.message)
  }
}
function importarDeportistas(){
  const d=$('#d')
  d.innerHTML=`<form id="form-importar-deportistas"><h3>Importar deportistas</h3>
    <p class="account-description">Carga deportistas desde Excel. Si varias filas tienen el mismo correo de acudiente, se reutiliza esa cuenta y se vinculan todos sus deportistas. Si el correo del deportista y del acudiente es el mismo, se crea solo el acceso del deportista. Los correos son opcionales: la ficha se importa, pero no se crea el acceso de la persona que no tenga correo. Si el otro sí tiene correo, su acceso se crea normalmente. Las fichas con restricción no reciben accesos.</p>
    <button class="btn sec" type="button" onclick="descargarPlantillaDeportistas()">Descargar plantilla</button>
    <label class="file-field">Archivo Excel<input name="archivo" type="file" accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" required></label>
    <p class="sub">Límite: 5 MB y 2.000 filas. Puedes dejar vacías las columnas de correo. El correo del deportista debe ser único; un correo de acudiente compartido vincula las fichas a la misma cuenta. Las filas inválidas o duplicadas se informarán.</p>
    <section id="importacion-progreso" class="import-progress" aria-live="polite" hidden>
      <div class="import-progress-heading"><b id="importacion-etapa">Preparando archivo...</b><span id="importacion-porcentaje">0%</span></div>
      <progress id="importacion-barra" max="100" value="0"></progress>
      <small id="importacion-contador" class="sub"></small>
    </section>
    <p id="importar-deportistas-error" class="form-message" role="alert"></p>
    <div class="f"><button class="btn sec" type="button" id="cancelar-importar-deportistas">Cancelar</button><button class="btn" type="submit">Importar</button></div>
  </form>`
  d.showModal()
  const form=d.querySelector('#form-importar-deportistas')
  d.querySelector('#cancelar-importar-deportistas').onclick=()=>d.close()
  const actualizarProgreso=(porcentaje,etapa,contador='')=>{
    const panel=d.querySelector('#importacion-progreso')
    if(!panel)return
    const valor=Math.max(0,Math.min(100,Math.round(porcentaje)))
    panel.hidden=false
    d.querySelector('#importacion-barra').value=valor
    d.querySelector('#importacion-porcentaje').textContent=`${valor}%`
    d.querySelector('#importacion-etapa').textContent=etapa
    d.querySelector('#importacion-contador').textContent=contador
  }
  const esperar=milisegundos=>new Promise(resolve=>setTimeout(resolve,milisegundos))
  const enviarArchivo=onProgress=>new Promise((resolve,reject)=>{
    const solicitud=new XMLHttpRequest()
    solicitud.open('POST','/alumnos/importar-excel')
    if(tok())solicitud.setRequestHeader('Authorization','Bearer '+tok())
    solicitud.upload.onprogress=evento=>{
      if(evento.lengthComputable)onProgress(evento.loaded/evento.total)
    }
    solicitud.onload=()=>{
      let body={}
      try{body=JSON.parse(solicitud.responseText)}catch{}
      if(solicitud.status>=200&&solicitud.status<300)resolve(body)
      else reject(new Error(
        body.detail
        ||([502,504].includes(solicitud.status)
          ?'El servidor interrumpió la recepción del archivo antes de iniciar el trabajo. Intenta nuevamente.'
          :`Error ${solicitud.status}`),
      ))
    }
    solicitud.onerror=()=>reject(new Error('Se perdió la conexión mientras se enviaba el archivo.'))
    solicitud.send(new FormData(form))
  })
  form.onsubmit=async event=>{
    event.preventDefault()
    const submit=form.querySelector('[type="submit"]')
    const cancelar=d.querySelector('#cancelar-importar-deportistas')
    const error=d.querySelector('#importar-deportistas-error')
    submit.disabled=true
    cancelar.disabled=true
    error.textContent=''
    try{
      w()
      actualizarProgreso(0,'Subiendo archivo...')
      const trabajo=await enviarArchivo(fraccion=>{
        actualizarProgreso(fraccion*20,`Subiendo archivo · ${Math.round(fraccion*100)}%`)
      })
      actualizarProgreso(20,'Archivo recibido. Iniciando importación...')
      let estado
      let erroresConsulta=0
      do{
        try{
          estado=await api(`/alumnos/importar-excel/${trabajo.id}`)
          erroresConsulta=0
        }catch(errorConsulta){
          erroresConsulta++
          if(erroresConsulta>=5)throw errorConsulta
          await esperar(1000)
          continue
        }
        actualizarProgreso(
          20+estado.progreso*0.8,
          estado.etapa,
          estado.total_filas
            ? estado.etapa==='Validando filas del archivo'
              ? `${estado.filas_procesadas} de ${estado.total_filas} filas revisadas`
              : `${estado.deportistas_importados} deportistas importados de ${estado.total_filas} filas`
            : '',
        )
        if(['Completada','Error'].includes(estado.estado))break
        await esperar(800)
      }while(true)
      if(estado.estado==='Error'){
        const parcial=estado.deportistas_importados
          ?` Se alcanzaron a guardar ${estado.deportistas_importados} deportistas antes del error; si reintentas, las fichas existentes se omitirán.`
          :''
        throw new Error((estado.detalle_error||'La importación no pudo completarse.')+parcial)
      }
      const body=estado.resultado||{}
      await load()
      d.close()
      render()
      const detalles=(body.errores||[]).slice(0,5).map(item=>`Fila ${item.fila}: ${item.error}`).join('\n')
      const restantes=Math.max(0,(body.errores||[]).length-5)
      const omitidos=(body.omitidos||[]).slice(0,5).map(item=>`Fila ${item.fila}: ${item.motivo}`).join('\n')
      const omitidosRestantes=Math.max(0,(body.omitidos||[]).length-5)
      const fallosCorreo=(body.correos_con_error||[]).slice(0,5).map(item=>`Filas ${(item.filas||[]).join(', ')} (${item.cuenta}): ${item.error}`).join('\n')
      alert(`Importación terminada.\nDeportistas registrados: ${body.importados}.\nFichas sin documento: ${body.fichas_sin_documento||0}.\nAccesos creados inactivos por documento pendiente: ${body.accesos_inactivos_por_documento_pendiente||0}. Se activan al completar documento y nombre.\nOmitidos porque el deportista ya estaba registrado o repetido en el archivo: ${body.omitidos_duplicados||0}.\nCuentas de deportistas creadas: ${body.cuentas_deportistas_creadas}.\nCuentas de acudiente nuevas: ${body.cuentas_acudientes_nuevas}.\nAcudientes con correo compartido con deportista (sin acceso adicional): ${body.fichas_sin_acceso_acudiente_por_correo_compartido||0}.\nFichas sin correo del deportista (sin acceso): ${body.fichas_sin_correo_deportista||0}.\nFichas sin correo del acudiente (sin acceso): ${body.fichas_sin_correo_acudiente||0}.\nAccesos restringidos: ${body.accesos_restringidos||0}.\nCorreos enviados: ${body.correos_enviados}.\nFilas con error: ${body.con_error}.${detalles?'\n\n'+detalles:''}${restantes?`\nY ${restantes} filas con error más.`:''}${omitidos?'\n\nFilas omitidas por duplicado:\n'+omitidos:''}${omitidosRestantes?`\nY ${omitidosRestantes} deportistas duplicados más.`:''}${fallosCorreo?'\n\nCorreos no enviados:\n'+fallosCorreo:''}`)
    }catch(errorImportacion){
      if(errorImportacion!==0)error.textContent='No se pudo importar el archivo: '+errorImportacion.message
    }finally{
      submit.disabled=false
      cancelar.disabled=false
    }
  }
}
function nuevoPlan(){F('Nuevo plan',[{n:'nombre',l:'Nombre del plan'},{n:'descripcion',l:'Descripción (opcional)',r:0},{n:'precio',l:'Precio',t:'number',x:'min=0 step=0.01'},{n:'duracion_dias',l:'Duración en días',t:'number',v:30,x:'min=1 step=1'}],v=>post('pl',{descripcion:v.descripcion,nombre:v.nombre,precio:+v.precio,duracion_dias:+v.duracion_dias}))}
function editarPlan(id){
  const seleccionado=S.pl.find(item=>item.id===id);
  if(!seleccionado)return;
  const dialog=F('Editar plan · '+g(seleccionado,'nombre'),[
    {n:'nombre',l:'Nombre del plan',v:g(seleccionado,'nombre')},
    {n:'descripcion',l:'Descripción (opcional)',v:g(seleccionado,'descripcion'),r:0},
    {n:'precio',l:'Precio',t:'number',v:precio(seleccionado),x:'min=0 step=0.01'},
    {n:'duracion_dias',l:'Duración en días',t:'number',v:g(seleccionado,'duracion_dias'),x:'min=1 step=1'},
  ],async valores=>{
    w();
    await api(RUTAS.pl+id,'PUT',{
      nombre:valores.nombre.trim(),
      descripcion:valores.descripcion.trim()||null,
      precio:+valores.precio,
      duracion_dias:+valores.duracion_dias,
    });
    await load();
  });
  dialog.querySelector('h3').insertAdjacentHTML(
    'afterend',
    '<p class="sub">El precio y la duración nuevos aplican solo a membresías nuevas. Las ya creadas y sus renovaciones conservan sus condiciones.</p>',
  );
}
function clonarPlan(id){
  const seleccionado=S.pl.find(item=>item.id===id);
  if(!seleccionado)return;
  F('Clonar plan',[
    {n:'nombre',l:'Nombre del nuevo plan',v:`${g(seleccionado,'nombre')} (copia)`},
    {n:'descripcion',l:'Descripción (opcional)',v:g(seleccionado,'descripcion')||'',r:0},
    {n:'precio',l:'Precio',t:'number',v:precio(seleccionado),x:'min=0 step=0.01'},
    {n:'duracion_dias',l:'Duración en días',t:'number',v:g(seleccionado,'duracion_dias'),x:'min=1 step=1'},
  ],valores=>post('pl',{
    nombre:valores.nombre.trim(),
    descripcion:valores.descripcion.trim()||null,
    precio:Number(valores.precio),
    duracion_dias:Number(valores.duracion_dias),
  }));
}
function siguienteCorte(fecha,dia,inclusivo=true){
  const [anio,mes,valorDia]=fecha.split('-').map(Number);
  let candidato=new Date(anio,mes-1,dia,12);
  const objetivo=new Date(anio,mes-1,valorDia,12);
  if(candidato<objetivo||(!inclusivo&&candidato.getTime()===objetivo.getTime())){
    candidato=new Date(anio,mes,dia,12);
  }
  return candidato.toISOString().slice(0,10);
}
function fechaFinConCorte(fechaInicio,duracion,dia){
  return siguienteCorte(add(fechaInicio,duracion),Number(dia));
}
function asignarPlan(alumnoId){
  const alumno=S.al.find(item=>item.id===alumnoId);
  if(!alumno)return;
  const disponibles=S.pl.filter(item=>item.activo!==false);
  if(!disponibles.length)return alert('Primero crea un plan activo en la página Planes.');
  F('Asignar plan · '+nom(alumno),[
    {n:'plan_id',l:'Plan',o:opts(disponibles,item=>planTxt(item))},
    {n:'fecha_inicio',l:'Vigente desde',t:'date',v:hoy()},
    {n:'corte_dia',l:'Fecha de corte mensual',o:[['1','Día 1 de cada mes'],['15','Día 15 de cada mes']]},
  ],async valores=>{
    const seleccionado=S.pl.find(item=>item.id==valores.plan_id);
    if(!seleccionado)throw new Error('El plan seleccionado ya no está disponible.');
    await post('su',{
      alumno_id:alumnoId,
      plan_id:+valores.plan_id,
      fecha_inicio:valores.fecha_inicio,
      fecha_fin:fechaFinConCorte(valores.fecha_inicio,seleccionado.duracion_dias,+valores.corte_dia),
      corte_dia:+valores.corte_dia,
    });
  });
}
function editarPlanAsignado(suscripcionId){
  const suscripcion=S.su.find(item=>item.id===suscripcionId);
  if(!suscripcion)return;
  const planesDisponibles=S.pl.filter(item=>
    item.activo!==false||Number(item.id)===Number(suscripcion.plan_id)
  );
  if(!planesDisponibles.length)return alert('No hay planes activos disponibles.');
  const dialog=F('Corregir plan asignado',[
    {n:'plan_id',l:'Plan',o:opts(planesDisponibles,item=>planTxt(item)),v:String(suscripcion.plan_id)},
  ],async valores=>{
    const planSeleccionado=planesDisponibles.find(item=>Number(item.id)===Number(valores.plan_id));
    if(!planSeleccionado)throw new Error('El plan seleccionado ya no está disponible.');
    await api(`${RUTAS.su}${suscripcion.id}`,'PUT',{
      alumno_id:suscripcion.alumno_id,
      plan_id:planSeleccionado.id,
      fecha_inicio:suscripcion.fecha_inicio,
      fecha_fin:suscripcion.fecha_fin,
      corte_dia:suscripcion.corte_dia,
    });
    await load();
  });
  dialog.querySelector('h3').insertAdjacentHTML(
    'afterend',
    '<p class="sub">Se conservarán las fechas del periodo. Los abonos de este periodo seguirán aplicados al saldo; cada pago mantendrá en su historial el plan con que se registró.</p>',
  );
}
async function eliminarAsignacionPlan(suscripcionId){
  const suscripcion=S.su.find(item=>item.id===suscripcionId);
  if(!suscripcion)return;
  const alumno=S.al.find(item=>item.id===suscripcion.alumno_id);
  const seleccionado=plan(suscripcion.plan_id);
  const nombrePlan=seleccionado?g(seleccionado,'nombre'):'este plan';
  if(!confirm(`¿Quitar ${nombrePlan} de ${alumno?nom(alumno):'este deportista'}? Solo se puede quitar si no tiene pagos o solicitudes asociados.`))return;
  try{
    w();
    await api(RUTAS.su+suscripcionId,'DELETE');
    await load();
    render();
  }catch(error){
    alert('No se pudo quitar la asignación: '+error.message);
  }
}
function editarCorteSuscripcion(suscripcionId){
  const suscripcion=S.su.find(item=>item.id===suscripcionId);
  if(!suscripcion)return;
  const dialog=F('Editar fecha de corte y vencimiento',[
    {n:'corte_dia',l:'Fecha de corte mensual',o:[['1','Día 1 de cada mes'],['15','Día 15 de cada mes']],v:String(suscripcion.corte_dia||1)},
    {n:'fecha_fin',l:'Fecha de vencimiento',t:'date',v:suscripcion.fecha_fin},
  ],async valores=>{
    w();
    await api(`${RUTAS.su}${suscripcion.id}`,'PUT',{
      alumno_id:suscripcion.alumno_id,
      plan_id:suscripcion.plan_id,
      fecha_inicio:suscripcion.fecha_inicio,
      fecha_fin:valores.fecha_fin,
      corte_dia:Number(valores.corte_dia),
    });
    await load();
  });
  dialog.querySelector('h3').insertAdjacentHTML(
    'afterend',
    '<p class="sub">La fecha de vencimiento debe coincidir con el día de corte. Los pagos ya registrados para este periodo conservarán su aplicación al actualizar el periodo.</p>',
  );
}
function nuevoAcceso(){
  const d=$('#d');
  const alumnos=S.al.filter(act);
  const roles=[
    ['administrador','Administrador'],
    ['entrenador','Coach'],
    ['colaborador','Colaborador'],
    ['alumno','Deportista'],
    ['acudiente','Acudiente'],
  ];
  d.innerHTML=`<form id="form-acceso"><h3>Crear acceso</h3>
    <label>Tipo de cuenta<select name="rol" id="acceso-rol">${roles.map(([id,nombre])=>`<option value="${id}">${nombre}</option>`).join('')}</select><small>Al elegir Coach aparecerán los campos para cargar su documentación, ahora o después.</small></label>
    <label>Nombre de usuario<input name="username" required maxlength="50" autocomplete="off"></label>
    <label>Correo electrónico<input name="email" type="email" required maxlength="100"></label>
    <label>Contraseña inicial<input name="password" type="password" required minlength="8" maxlength="1024" autocomplete="new-password"></label>
    <label id="campo-valor-hora" hidden>Valor hora del coach COP<input name="valor_hora" type="number" min="0" step="100" value="0"></label>
    <fieldset id="documentos-coach" class="link-fieldset" hidden><legend>Documentación opcional del coach</legend>
      <label>Foto<input name="foto" type="file" accept="image/jpeg,image/png"></label>
      <label>Certificación laboral<input name="certificacion_laboral" type="file" accept="application/pdf,image/jpeg,image/png"></label>
      <label>Tarjeta de entrenador<input name="tarjeta_entrenador" type="file" accept="application/pdf,image/jpeg,image/png"></label>
      <label>Copia del documento<input name="documento_identidad" type="file" accept="application/pdf,image/jpeg,image/png"></label>
      <small>Puedes crear el acceso sin documentos y cargarlos después desde Accesos. JPG/PNG para la foto; cada archivo admite PDF, JPG o PNG y hasta 5 MB.</small>
    </fieldset>
    <fieldset id="alumnos-vinculados" class="link-fieldset" hidden><legend>Vincular deportistas ya registrados</legend>
      <div id="acceso-alumnos" class="check-list"></div>
      <p id="sin-deportistas" class="empty" hidden>No hay deportistas activos para vincular.</p>
      <small>Para un acudiente, marca todos los deportistas a su cargo.</small>
    </fieldset>
    <label id="opcion-nuevo-deportista" class="check-option" hidden><input id="crear-deportista-ahora" type="checkbox"><span>El deportista aún no está registrado; crear su ficha ahora</span></label>
    <fieldset id="datos-nuevo-deportista" class="link-fieldset" hidden><legend>Datos del deportista</legend>
      <label>Documento<input name="documento_deportista" maxlength="20"></label>
      <label>Nombre completo<input name="nombre_deportista" maxlength="120"></label>
      <label>Sexo<select name="sexo_deportista" required><option value="">Selecciona el sexo</option><option value="Masculino">Masculino</option><option value="Femenino">Femenino</option></select></label>
      <label>Fecha de nacimiento<input name="fecha_nacimiento_deportista" type="date"></label>
      <label>Teléfono del deportista<input name="telefono_deportista" type="tel" maxlength="20"></label>
      <label>Nombre del acudiente (opcional)<input name="nombre_acudiente_deportista" maxlength="120"></label>
      <label>Teléfono del acudiente (opcional)<input name="telefono_acudiente_deportista" type="tel" maxlength="20"></label>
    </fieldset>
    <p id="acceso-error" class="empty" role="alert"></p>
    <div class="f"><button class="btn sec" value="x" formnovalidate>Cancelar</button><button class="btn" value="ok">Crear acceso</button></div>
  </form>`;
  d.showModal();
  const form=d.querySelector('#form-acceso');
  const rol=form.elements.rol;
  const lista=d.querySelector('#acceso-alumnos');
  const vinculo=d.querySelector('#alumnos-vinculados');
  const opcionNuevo=d.querySelector('#opcion-nuevo-deportista');
  const checkboxNuevo=d.querySelector('#crear-deportista-ahora');
  const datosNuevo=d.querySelector('#datos-nuevo-deportista');
  const documentosCoach=d.querySelector('#documentos-coach');
  const campoValorHora=d.querySelector('#campo-valor-hora');
  const actualizarVinculo=()=>{
    const seleccionados=new Set([...lista.querySelectorAll('input:checked')].map(input=>input.value));
    const necesitaVinculo=['alumno','acudiente'].includes(rol.value);
    vinculo.hidden=!necesitaVinculo;
    opcionNuevo.hidden=rol.value!=='acudiente';
    documentosCoach.hidden=rol.value!=='entrenador';
    campoValorHora.hidden=rol.value!=='entrenador';
    form.elements.valor_hora.required=rol.value==='entrenador';
    lista.innerHTML=alumnos.map(a=>`<label class="check-option"><input type="${rol.value==='acudiente'?'checkbox':'radio'}" name="alumno_ids" value="${a.id}" ${seleccionados.has(String(a.id))?'checked':''}><span><b>${nom(a)}</b><small>${g(a,'categoria')}</small></span></label>`).join('');
    d.querySelector('#sin-deportistas').hidden=alumnos.length>0;
    if(rol.value!=='acudiente')checkboxNuevo.checked=false;
    datosNuevo.hidden=rol.value!=='acudiente'||!checkboxNuevo.checked;
    for(const input of datosNuevo.querySelectorAll('[name="documento_deportista"],[name="nombre_deportista"],[name="sexo_deportista"]')){
      input.required=!datosNuevo.hidden;
    }
  };
  rol.addEventListener('change',actualizarVinculo);
  checkboxNuevo.addEventListener('change',actualizarVinculo);
  actualizarVinculo();
  let accesoCreado=null;
  form.onsubmit=async e=>{
    e.preventDefault();
    if(e.submitter.value!=='ok')return d.close();
    const error=d.querySelector('#acceso-error');
    const alumno_ids=['alumno','acudiente'].includes(rol.value)
      ? [...lista.querySelectorAll('input:checked')].map(input=>Number(input.value))
      : [];
    if(rol.value==='alumno'&&alumno_ids.length!==1){
      error.textContent='Selecciona un deportista para vincular a esta cuenta.';
      return;
    }
    if(rol.value==='acudiente'&&!alumno_ids.length&&!checkboxNuevo.checked){
      error.textContent='Marca al menos un deportista o registra uno nuevo.';
      return;
    }
    const data=new FormData(form);
    const payload={
      username:data.get('username').trim(),
      email:data.get('email').trim(),
      password:data.get('password'),
      rol:rol.value,
      alumno_ids,
      valor_hora:rol.value==='entrenador'?Number(data.get('valor_hora')||0):0,
    };
    if(checkboxNuevo.checked){
      payload.nuevo_deportista={
        documento:data.get('documento_deportista').trim(),
        nombre_completo:data.get('nombre_deportista').trim(),
        sexo:data.get('sexo_deportista'),
      };
      for(const [campo,nombre] of [
        ['fecha_nacimiento_deportista','fecha_nacimiento'],
        ['telefono_deportista','telefono'],
        ['nombre_acudiente_deportista','nombre_acudiente'],
        ['telefono_acudiente_deportista','telefono_acudiente'],
      ]){
        const valor=data.get(campo).trim();
        if(valor)payload.nuevo_deportista[nombre]=valor;
      }
    }
    try{
      w();
      const creado=accesoCreado||await api('/usuarios/','POST',payload);
      accesoCreado=creado;
      rol.disabled=true;
      if(rol.value==='entrenador'){
        const documentos=new FormData();
        let cantidadDocumentos=0;
        for(const tipo of ['foto','certificacion_laboral','tarjeta_entrenador','documento_identidad']){
          const archivo=form.elements[tipo].files[0];
          if(!archivo)continue;
          if(archivo.size>5*1024*1024)throw new Error('El archivo «'+archivo.name+'» supera 5 MB.');
          documentos.append(tipo,archivo);
          cantidadDocumentos++;
        }
        if(cantidadDocumentos){
          const respuesta=await fetch(`/usuarios/${creado.id}/documentos-entrenador`,{
            method:'POST',
            headers:tok()?{Authorization:'Bearer '+tok()}:{},
            body:documentos,
          });
          const body=await respuesta.json().catch(()=>({}));
          if(!respuesta.ok)throw new Error(body.detail||'No se pudieron guardar los documentos.');
        }
      }
      await load();
      d.close();
      render();
    }catch(error){
      d.querySelector('#acceso-error').textContent=accesoCreado
        ?'La cuenta fue creada, pero faltó completar los documentos: '+error.message
        :'No se pudo crear el acceso: '+error.message;
    }
  };
}
async function gestionarDocumentosAlumno(alumnoId){
  const alumno=S.al.find(item=>item.id===alumnoId);
  if(!alumno)return;
  const d=$('#d');
  d.innerHTML=`<form id="form-documento-alumno" enctype="multipart/form-data">
    <h3>Documentación · ${esc(nom(alumno))}</h3>
    <label>Tipo de documento<select name="tipo" required><option value="">Selecciona el documento</option>${TIPOS_DOCUMENTO_DEPORTISTA.map(tipo=>`<option value="${esc(tipo)}">${esc(tipo)}</option>`).join('')}</select></label>
    <label>Archivo<input name="archivo" type="file" accept="application/pdf,image/jpeg,image/png" required></label>
    <p class="sub">Cada tipo se carga por separado. PDF, JPG o PNG de máximo 5 MB. Si ya existe el tipo, se reemplazará el archivo anterior.</p>
    <p id="documentos-alumno-error" class="empty" role="alert"></p>
    <button class="btn" type="submit">Subir documento</button>
    <div id="documentos-alumno-lista"></div>
    <div class="f"><button class="btn sec" type="button" id="cerrar-documentos-alumno">Cerrar</button></div>
  </form>`;
  d.showModal();
  const form=d.querySelector('#form-documento-alumno');
  const error=d.querySelector('#documentos-alumno-error');
  const lista=d.querySelector('#documentos-alumno-lista');
  d.querySelector('#cerrar-documentos-alumno').onclick=()=>d.close();

  const actualizarLista=async()=>{
    try{
      const documentos=await api(`/alumnos/${alumnoId}/documentos`);
      lista.innerHTML=documentos.length
        ?`<h4>Documentos cargados (${documentos.length})</h4>${documentos.map(documento=>`<div class="r"><div><b>${g(documento,'tipo')}</b><small>${g(documento,'nombre_archivo')} · ${g(documento,'creado_en')}</small></div><div><button class="btn sec" type="button" onclick="abrirArchivoProtegido('/alumnos/${alumnoId}/documentos/${documento.id}')">Ver</button> <button class="btn sec" type="button" onclick="eliminarDocumentoAlumno(${alumnoId},${documento.id})">Eliminar</button></div></div>`).join('')}`
        :'<p class="empty">Todavía no hay documentos cargados.</p>';
    }catch(cargaError){
      error.textContent='No se pudieron consultar los documentos: '+cargaError.message;
    }
  };
  form.onsubmit=async event=>{
    event.preventDefault();
    const archivo=form.elements.archivo.files[0];
    if(!archivo)return;
    if(archivo.size>5*1024*1024){
      error.textContent='El documento supera el límite de 5 MB.';
      return;
    }
    error.textContent='';
    const datos=new FormData(form);
    try{
      w();
      const response=await fetch(`/alumnos/${alumnoId}/documentos`,{
        method:'POST',
        headers:tok()?{Authorization:'Bearer '+tok()}:{},
        body:datos,
      });
      const body=await response.json().catch(()=>({}));
      if(response.status===401){location='/login';return;}
      if(!response.ok)throw new Error(body.detail||'Error '+response.status);
      form.reset();
      await actualizarLista();
    }catch(errorCarga){
      error.textContent='No se pudo subir el documento: '+errorCarga.message;
    }
  };
  await actualizarLista();
}
async function eliminarDocumentoAlumno(alumnoId,documentoId){
  if(!confirm('¿Eliminar este documento?'))return;
  try{
    await api(`/alumnos/${alumnoId}/documentos/${documentoId}`,'DELETE');
    $('#d').close();
    await gestionarDocumentosAlumno(alumnoId);
  }catch(error){
    alert('No se pudo eliminar el documento: '+error.message);
  }
}
async function eliminarAcceso(id){
  if(!confirm('¿Eliminar este acceso? La ficha del deportista y sus registros no se eliminarán.'))return;
  try{
    await api('/usuarios/'+id,'DELETE');
    await load();
    render();
  }catch(error){
    alert('No se pudo eliminar el acceso: '+error.message);
  }
}
async function restablecerContrasenaAcceso(usuarioId){
  const usuario=S.usuarios.find(item=>item.id===usuarioId);
  if(!usuario||!usuario.activo)return;
  if(!confirm(`¿Enviar una contraseña temporal a ${usuario.email}? Vence en 30 minutos y solo sirve para establecer una contraseña nueva.`))return;
  try{
    w();
    const respuesta=await api(`/usuarios/${usuario.id}/restablecer-contrasena`,'POST');
    alert(respuesta.mensaje);
  }catch(error){
    alert('No se pudo enviar la contraseña temporal: '+error.message);
  }
}
function gestionarDocumentosCoach(usuarioId){
  const usuario=S.usuarios.find(item=>item.id===usuarioId);
  if(!usuario||usuario.rol!=='entrenador')return;
  const etiquetas=[
    ['foto','Foto del coach','image/jpeg,image/png'],
    ['certificacion_laboral','Certificación laboral','application/pdf,image/jpeg,image/png'],
    ['tarjeta_entrenador','Tarjeta de entrenador','application/pdf,image/jpeg,image/png'],
    ['documento_identidad','Copia del documento','application/pdf,image/jpeg,image/png'],
  ];
  const d=$('#d');
  d.innerHTML=`<form id="form-documentos-coach"><h3>Documentos · ${g(usuario,'username')}</h3>
    ${etiquetas.map(([tipo,nombre,accept])=>`<label>${nombre}${(usuario.documentos_entrenador||[]).includes(tipo)?' · Cargado':''}<input name="${tipo}" type="file" accept="${accept}"></label>${(usuario.documentos_entrenador||[]).includes(tipo)?`<button class="btn sec" type="button" onclick="abrirArchivoProtegido('/usuarios/${usuarioId}/documentos-entrenador/${tipo}')">Ver ${nombre.toLowerCase()}</button>`:''}`).join('')}
    <p class="sub">Selecciona solo los documentos que quieras agregar o reemplazar. Máximo 5 MB por archivo.</p>
    <p id="documentos-coach-error" class="empty" role="alert"></p>
    <div class="f"><button class="btn sec" type="button" id="cancelar-documentos-coach">Cancelar</button><button class="btn" type="submit">Guardar documentos</button></div>
  </form>`;
  d.showModal();
  const form=d.querySelector('#form-documentos-coach');
  d.querySelector('#cancelar-documentos-coach').onclick=()=>d.close();
  form.onsubmit=async event=>{
    event.preventDefault();
    const archivos=etiquetas.map(([tipo])=>[tipo,form.elements[tipo].files[0]]).filter(([,archivo])=>archivo);
    if(!archivos.length){
      d.querySelector('#documentos-coach-error').textContent='Selecciona al menos un documento.';
      return;
    }
    if(archivos.some(([,archivo])=>archivo.size>5*1024*1024)){
      d.querySelector('#documentos-coach-error').textContent='Cada documento debe pesar máximo 5 MB.';
      return;
    }
    try{
      const datos=new FormData();
      archivos.forEach(([tipo,archivo])=>datos.append(tipo,archivo));
      const response=await fetch(`/usuarios/${usuarioId}/documentos-entrenador`,{
        method:'POST',
        headers:tok()?{Authorization:'Bearer '+tok()}:{},
        body:datos,
      });
      const body=await response.json().catch(()=>({}));
      if(!response.ok)throw new Error(body.detail||'Error '+response.status);
      await load();
      d.close();
      render();
    }catch(error){
      d.querySelector('#documentos-coach-error').textContent='No se pudieron guardar: '+error.message;
    }
  };
}
function editarAcceso(usuarioId){
  const usuario=S.usuarios.find(item=>item.id===usuarioId);
  if(!usuario)return;
  const d=$('#d');
  const roles=[
    ['administrador','Administrador'],
    ['entrenador','Coach'],
    ['colaborador','Colaborador'],
    ['alumno','Deportista'],
    ['acudiente','Acudiente'],
  ];
  const alumnos=S.al;
  const vinculados=new Set(usuario.alumno_ids||[]);
  d.innerHTML=`<form id="form-editar-acceso"><h3>Editar acceso</h3>
    <label>Tipo de cuenta<select name="rol">${roles.map(([id,nombre])=>`<option value="${id}" ${usuario.rol===id?'selected':''}>${nombre}</option>`).join('')}</select></label>
    <label>Nombre de usuario<input name="username" required maxlength="50" value="${g(usuario,'username')}"></label>
    <label>Correo electrónico<input name="email" type="email" required maxlength="100" value="${g(usuario,'email')}"></label>
    <label>Estado<select name="activo"><option value="true" ${usuario.activo?'selected':''}>Activo</option><option value="false" ${!usuario.activo?'selected':''}>Inactivo</option></select></label>
    <label id="editar-campo-valor-hora" ${usuario.rol==='entrenador'?'':'hidden'}>Valor hora del coach COP<input name="valor_hora" type="number" min="0" step="100" value="${Number(usuario.valor_hora||0)}"></label>
    <fieldset id="editar-alumnos-vinculados" class="link-fieldset" hidden><legend>Deportistas vinculados</legend>
      <div class="check-list">${alumnos.map(a=>`<label class="check-option"><input type="checkbox" name="alumno_ids" value="${a.id}" ${vinculados.has(a.id)?'checked':''} ${!act(a)&&!vinculados.has(a.id)?'disabled':''}><span><b>${nom(a)}</b><small>${g(a,'categoria')}${act(a)?'':' · Inactivo'}</small></span></label>`).join('')}</div>
      <small>Un deportista puede tener una cuenta propia; el acudiente puede vincular varios.</small>
    </fieldset>
    <p id="editar-acceso-error" class="empty" role="alert"></p>
    <div class="f"><button class="btn sec" value="x" formnovalidate>Cancelar</button><button class="btn" value="ok">Guardar cambios</button></div>
  </form>`;
  d.showModal();
  const form=d.querySelector('#form-editar-acceso');
  const selectorRol=form.elements.rol;
  const selectorAlumnos=[...form.querySelectorAll('input[name="alumno_ids"]')];
  const campoAlumnos=d.querySelector('#editar-alumnos-vinculados');
  const campoValorHora=d.querySelector('#editar-campo-valor-hora');
  const actualizarVinculos=()=>{
    const necesitaVinculo=['alumno','acudiente'].includes(selectorRol.value);
    campoAlumnos.hidden=!necesitaVinculo;
    campoValorHora.hidden=selectorRol.value!=='entrenador';
    form.elements.valor_hora.required=selectorRol.value==='entrenador';
    if(selectorRol.value==='alumno'){
      const marcados=selectorAlumnos.filter(input=>input.checked);
      marcados.slice(1).forEach(input=>input.checked=false);
    }
  };
  selectorRol.addEventListener('change',actualizarVinculos);
  selectorAlumnos.forEach(input=>input.addEventListener('change',()=>{
    if(selectorRol.value==='alumno'&&input.checked){
      selectorAlumnos.filter(otro=>otro!==input).forEach(otro=>otro.checked=false);
    }
  }));
  actualizarVinculos();
  form.onsubmit=async event=>{
    event.preventDefault();
    if(event.submitter.value!=='ok')return d.close();
    const alumno_ids=['alumno','acudiente'].includes(selectorRol.value)
      ? selectorAlumnos.filter(input=>input.checked).map(input=>Number(input.value))
      : [];
    if(selectorRol.value==='alumno'&&alumno_ids.length!==1){
      d.querySelector('#editar-acceso-error').textContent='Selecciona un deportista para vincular a esta cuenta.';
      return;
    }
    if(selectorRol.value==='acudiente'&&!alumno_ids.length){
      d.querySelector('#editar-acceso-error').textContent='Vincula al menos un deportista a esta cuenta.';
      return;
    }
    try{
      await api('/usuarios/'+usuario.id,'PUT',{
        username:form.elements.username.value.trim(),
        email:form.elements.email.value.trim(),
        rol:selectorRol.value,
        activo:form.elements.activo.value==='true',
        alumno_ids,
        valor_hora:selectorRol.value==='entrenador'?Number(form.elements.valor_hora.value||0):0,
      });
      await load();
      d.close();
      render();
    }catch(error){
      d.querySelector('#editar-acceso-error').textContent='No se pudieron guardar los cambios: '+error.message;
    }
  };
}
function editarContrasena(usuarioId){
  const usuario=S.usuarios.find(item=>item.id===usuarioId);
  if(!usuario)return;
  const d=$('#d');
  d.innerHTML=`<form id="form-contrasena"><h3>Cambiar contraseña</h3>
    <p class="sub">Cuenta: <b>${g(usuario,'username')}</b></p>
    <label>Nueva contraseña<input name="password" type="password" required minlength="8" maxlength="1024" autocomplete="new-password"></label>
    <label>Confirmar nueva contraseña<input name="confirmacion" type="password" required minlength="8" maxlength="1024" autocomplete="new-password"></label>
    <p id="contrasena-error" class="empty" role="alert"></p>
    <div class="f"><button class="btn sec" value="x" formnovalidate>Cancelar</button><button class="btn" value="ok">Guardar contraseña</button></div>
  </form>`;
  d.showModal();
  const form=d.querySelector('#form-contrasena');
  form.onsubmit=async event=>{
    event.preventDefault();
    if(event.submitter.value!=='ok')return d.close();
    const data=new FormData(form);
    const password=data.get('password');
    if(password!==data.get('confirmacion')){
      d.querySelector('#contrasena-error').textContent='Las contraseñas no coinciden.';
      return;
    }
    if(new TextEncoder().encode(password).length>1024){
      d.querySelector('#contrasena-error').textContent='La contraseña no puede superar 1024 bytes.';
      return;
    }
    try{
      await api('/usuarios/'+usuario.id,'PUT',{
        username:usuario.username,
        email:usuario.email,
        rol:usuario.rol,
        activo:usuario.activo,
        password,
        alumno_ids:usuario.alumno_ids||[],
      });
      d.close();
      alert('Contraseña actualizada para '+usuario.username+'.');
    }catch(error){
      d.querySelector('#contrasena-error').textContent='No se pudo actualizar: '+error.message;
    }
  };
}
function cambiarMiContrasena(){
  const d=$('#d');
  d.innerHTML=`<form id="form-mi-contrasena"><h3>Cambiar mi contraseña</h3>
    <label>Nueva contraseña<input name="new_password" type="password" required minlength="8" maxlength="1024" autocomplete="new-password"></label>
    <label>Confirmar nueva contraseña<input name="confirmacion" type="password" required minlength="8" maxlength="1024" autocomplete="new-password"></label>
    <p id="mi-contrasena-error" class="empty" role="alert"></p>
    <div class="f"><button id="cancelar-mi-contrasena" class="btn sec" type="button">Cancelar</button><button class="btn" type="submit">Guardar contraseña</button></div>
  </form>`;
  d.showModal();
  const form=d.querySelector('#form-mi-contrasena');
  d.querySelector('#cancelar-mi-contrasena').onclick=()=>d.close();
  form.onsubmit=async event=>{
    event.preventDefault();
    const data=new FormData(form);
    const newPassword=data.get('new_password');
    if(newPassword!==data.get('confirmacion')){
      d.querySelector('#mi-contrasena-error').textContent='Las contraseñas nuevas no coinciden.';
      return;
    }
    if(new TextEncoder().encode(newPassword).length>1024){
      d.querySelector('#mi-contrasena-error').textContent='La contraseña no puede superar 1024 bytes.';
      return;
    }
    try{
      const resultado=await api('/auth/me/password','POST',{
        new_password:newPassword,
      });
      actualizarToken(resultado.access_token);
      d.close();
      alert(resultado.mensaje);
    }catch(error){
      d.querySelector('#mi-contrasena-error').textContent='No se pudo actualizar: '+error.message;
    }
  };
}
async function guardarMiCuenta(event){
  event.preventDefault();
  const form=event.currentTarget;
  const error=form.querySelector('[data-error]');
  const boton=form.querySelector('[type="submit"]');
  const datos=Object.fromEntries(new FormData(form));
  datos.username=datos.username.trim();
  datos.email=datos.email.trim();
  boton.disabled=true;
  error.textContent='';
  try{
    w();
    const respuesta=await api('/auth/me','PUT',datos);
    actualizarToken(respuesta.access_token);
    await load();
    render();
    alert('Los datos de tu cuenta se actualizaron.');
  }catch(errorActualizacion){
    if(errorActualizacion!==0)error.textContent='No se pudieron guardar los cambios: '+errorActualizacion.message;
  }finally{
    boton.disabled=false;
  }
}
const plan=id=>S.pl.find(x=>x.id==id),precio=p=>+g(p,'precio')||0,planTxt=p=>g(p,'nombre')+' · '+$$(precio(p));
const metodo=()=>[{n:'metodo_pago',l:'Método de pago',o:METODOS.map(m=>[m,m])},{n:'referencia',l:'Referencia (opcional)',r:0},{n:'fecha_pago',l:'Fecha del pago',t:'date',v:hoy()}];
const pagar=(sid,v)=>post('pa',{suscripcion_id:sid,monto:+v.monto,fecha_pago:v.fecha_pago,metodo_pago:v.metodo_pago,referencia:v.referencia});
function elegirAlumno(){
  const l=S.al.filter(act);if(!l.length)return alert('Primero registra un deportista.');
  F('¿A quién le cobras?',[{n:'alumno',l:'Deportista',o:opts(l,nom)}],async v=>{setTimeout(()=>cobrar(+v.alumno),80)});
}
function cobrar(id,suscripcionId=null){
  const a=S.al.find(x=>x.id==id);if(!a)return;
  const membresias=S.su.filter(item=>item.alumno_id==id);
  if(!membresias.length){
    const planesActivos=S.pl.filter(item=>item.activo!==false);
    if(!planesActivos.length)return alert('Primero crea o activa un plan en la página Planes.');
    const d=F('Nueva membresía · '+nom(a),[{n:'plan',l:'Plan',o:opts(planesActivos,planTxt)},{n:'monto',l:'Monto cobrado',t:'number'},...metodo(),{n:'desde',l:'Membresía desde',t:'date',v:hoy()},{n:'corte_dia',l:'Fecha de corte mensual',o:[['1','Día 1 de cada mes'],['15','Día 15 de cada mes']]}],async v=>{
      const n=await post('su',{alumno_id:id,plan_id:+v.plan,fecha_inicio:v.desde,fecha_fin:fechaFinConCorte(v.desde,g(plan(v.plan),'duracion_dias')||30,+v.corte_dia),corte_dia:+v.corte_dia});
      await pagar(n.id,v);
    });
    const pl=d.querySelector('[name=plan]'),upd=()=>d.querySelector('[name=monto]').value=precio(plan(pl.value));
    pl.onchange=upd;upd();return;
  }
  const cobrables=membresias.filter(item=>
    item.estado_pago!=='Cortesía'&&(item.estado==='Vencida'||Number(item.saldo_pendiente)>0),
  );
  let s=suscripcionId
    ?membresias.find(item=>item.id==suscripcionId)
    :cobrables.length===1?cobrables[0]:cobrables.length?null:ultSu(id);
  if(!s&&cobrables.length>1){
    F('¿Qué plan deseas cobrar?',[{
      n:'suscripcion_id',
      l:'Plan asignado',
      o:opts(cobrables,item=>{
        const seleccionado=plan(item.plan_id);
        return`${seleccionado?g(seleccionado,'nombre'):'Plan'} · ${item.estado==='Vencida'?'venció '+item.fecha_fin:'saldo '+$$(item.saldo_pendiente)}`;
      }),
    }],valores=>setTimeout(()=>cobrar(id,+valores.suscripcion_id),80));
    return;
  }
  if(!s)return alert('No encontré la asignación que deseas cobrar.');
  const venc=s.estado=='Vencida',sp=+s.saldo_pendiente||0,p=plan(s.plan_id);
  if(s.estado_pago=='Cortesía')return alert('Es una membresía de cortesía: no requiere pago.');
  const recargo=Number(s.recargo_extemporaneo)||0;
  if(!venc&&sp<=0)return alert('La membresía de '+nom(a)+' ya está pagada hasta el '+s.fecha_fin+'. Podrás cobrar cuando venza.');
  const montoRenovacion=Number(s.precio_acordado??precio(p))+(venc?recargo:0);
  F((venc?'Renovar y cobrar · ':'Cobrar saldo · ')+nom(a),[
    {n:'monto',l:venc?'Monto de renovación (incluye recargo si está vencido)':'Monto (saldo pendiente)',t:'number',v:venc?montoRenovacion:sp,x:venc?`min=${montoRenovacion} max=${montoRenovacion} step=0.01 readonly`:`min=0.01 max=${sp} step=0.01`},
    ...metodo(),
  ],async v=>{
    let sid=s.id;
    if(venc){
      w();
      const renovada=await api(RUTAS.su+s.id+'/renovar','POST');
      sid=renovada.id;
      if(Number(v.monto)!==Number(renovada.saldo_pendiente)){
        throw new Error('El valor actualizado es '+$$(renovada.saldo_pendiente)+' e incluye el recargo por pago extemporáneo.');
      }
    }
    await pagar(sid,v);
  });
}
async function recibo(id){
  if(S.demo)return alert('Modo demostración: no hay recibos.');
  const v=window.open('','_blank');
  try{const r=await fetch('/pagos/'+id+'/recibo',{headers:{Authorization:'Bearer '+tok()}});if(!r.ok)throw 0;const t=await r.text();v.document.open();v.document.write(t);v.document.close()}
  catch(e){v&&v.close();alert('No se pudo abrir el recibo.')}
}
let asF=hoy(),asCs=[],asSesiones={};
const inicioSemanaHoras=add(hoy(),-((new Date(`${hoy()}T12:00:00`).getDay()+6)%7));
let desdeHorasCoach=inicioSemanaHoras,hastaHorasCoach=add(inicioSemanaHoras,6);
let mesPortal=new Date();
let mesSesiones=new Date();
let fechaSeleccionadaSesiones='';
let vistaSesiones='calendario';
function asistenciaDeSesion(alumnoId,sesion){
  const directa=S.as.find(item=>item.alumno_id==alumnoId&&String(item.sesion_id||'')===String(sesion.id));
  if(directa)return directa;
  const fecha=String(sesion.fecha_hora).slice(0,10);
  const mismaCategoriaMismoDia=S.sesiones.filter(item=>
    item.categoria===sesion.categoria&&String(item.fecha_hora).slice(0,10)===fecha,
  );
  return mismaCategoriaMismoDia.length===1
    ?S.as.find(item=>item.alumno_id==alumnoId&&!item.sesion_id&&String(item.fecha).slice(0,10)===fecha)
    :undefined;
}
const chk=id=>{
  const alumno=S.al.find(item=>item.id==id);
  const sesionId=asSesiones[g(alumno,'categoria')];
  const sesion=S.sesiones.find(item=>String(item.id)===String(sesionId));
  const registro=sesion
    ?asistenciaDeSesion(id,sesion)
    :S.as.find(item=>item.alumno_id==id&&!item.sesion_id&&String(item.fecha).slice(0,10)===asF);
  return!registro||registro.presente!==false?'checked':'';
};
function seleccionarCategoriaAsistencia(categoria,seleccionada){
  if(seleccionada&&!asCs.includes(categoria))asCs.push(categoria);
  if(!seleccionada)asCs=asCs.filter(item=>item!==categoria);
  render();
}
function seleccionarTodasCategoriasAsistencia(seleccionada){
  if(seleccionada)asCs=[];
  render();
}
function cambiarFechaAsistencia(fecha){
  asF=fecha;
  asSesiones={};
  render();
}
function seleccionarSesionAsistencia(indiceCategoria,sesionId){
  const categoria=cats()[indiceCategoria];
  if(!categoria)return;
  asSesiones[categoria]=sesionId;
  render();
}
async function guardarAsistencia(){
  const marcas=[...document.querySelectorAll('[data-al]')].map(c=>{
    const alumno=S.al.find(item=>item.id===Number(c.dataset.al));
    const sesionId=asSesiones[g(alumno,'categoria')];
    const sesion=S.sesiones.find(item=>String(item.id)===String(sesionId));
    return{alumno_id:Number(c.dataset.al),sesion_id:sesionId?Number(sesionId):null,fecha:asF,presente:c.checked,coach_id:sesion?.coach_id||null};
  });
  try{for(const m of marcas)await post('as',m,1);await load();alert('Asistencia guardada: '+marcas.length+' deportistas');render()}catch(x){alert('No se pudo guardar: '+x.message)}
}
async function consultarHorasCoach(){
  if(!desdeHorasCoach||!hastaHorasCoach)return;
  const query=`?desde=${encodeURIComponent(desdeHorasCoach)}&hasta=${encodeURIComponent(hastaHorasCoach)}`;
  try{
    const [resumen,registros]=await Promise.all([
      api('/horas-coach/resumen'+query),
      api('/horas-coach/trabajos'+query),
    ]);
    S.resumen_horas=resumen;
    S.horas_trabajadas=registros;
    render();
  }catch(error){
    alert('No se pudo consultar el control de horas: '+error.message);
  }
}
function editarValorHoraCoach(coachId){
  if(S.me.rol!=='administrador')return;
  const coach=S.usuarios.find(usuario=>usuario.id===coachId&&usuario.rol==='entrenador');
  if(!coach)return;
  const d=$('#d');
  d.innerHTML=`<form id="form-valor-hora-coach"><h3>Valor hora · ${esc(coach.username)}</h3>
    <label>Valor por hora (COP)<input name="valor_hora" type="number" min="0" max="100000000" step="100" value="${Number(coach.valor_hora||0)}" required></label>
    <p class="sub">El reporte multiplica este valor por las horas trabajadas registradas.</p>
    <p id="valor-hora-coach-error" class="empty" role="alert"></p>
    <div class="f"><button class="btn sec" type="button" id="cancelar-valor-hora">Cancelar</button><button class="btn" type="submit">Guardar valor hora</button></div></form>`;
  d.showModal();
  const form=d.querySelector('#form-valor-hora-coach');
  d.querySelector('#cancelar-valor-hora').onclick=()=>d.close();
  form.onsubmit=async event=>{
    event.preventDefault();
    try{
      await api('/usuarios/'+coach.id,'PUT',{
        username:coach.username,
        email:coach.email,
        rol:'entrenador',
        activo:coach.activo,
        alumno_ids:[],
        valor_hora:Number(form.elements.valor_hora.value),
      });
      await load();
      d.close();
      render();
    }catch(error){
      d.querySelector('#valor-hora-coach-error').textContent='No se pudo guardar el valor hora: '+error.message;
    }
  };
}
function cambiarRangoHorasCoach(campo,valor){
  if(campo==='desde')desdeHorasCoach=valor;
  if(campo==='hasta')hastaHorasCoach=valor;
  void consultarHorasCoach();
}
function formularioHorarioCoach(horario=null){
  if(S.me.rol!=='administrador')return;
  const coaches=S.usuarios.filter(usuario=>usuario.rol==='entrenador'&&usuario.activo);
  if(!coaches.length)return alert('Primero crea o activa una cuenta con rol Coach.');
  const dias=['Lunes','Martes','Miércoles','Jueves','Viernes','Sábado','Domingo'];
  const categorias=cats();
  const d=$('#d');
  d.innerHTML=`<form id="form-horario-coach"><h3>${horario?'Editar':'Asignar'} horario semanal</h3>
    <label>Coach<select name="coach_id" required>${coaches.map(coach=>`<option value="${coach.id}" ${Number(horario?.coach_id)===coach.id?'selected':''}>${g(coach,'username')}</option>`).join('')}</select></label>
    ${horario
      ?`<label>Día<select name="dia_semana" required>${dias.map((dia,index)=>`<option value="${index}" ${Number(horario.dia_semana)===index?'selected':''}>${dia}</option>`).join('')}</select></label>
        <label>Categoría<select name="categoria" required>${categorias.map(categoria=>`<option value="${esc(categoria)}" ${categoria===horario.categoria?'selected':''}>${esc(categoria)}</option>`).join('')}</select></label>`
      :`<fieldset class="link-fieldset"><legend>Días de trabajo</legend><div class="check-list">${dias.map((dia,index)=>`<label class="check-option"><input type="checkbox" name="dias_semana" value="${index}"><span>${dia}</span></label>`).join('')}</div></fieldset>
        <fieldset class="link-fieldset"><legend>Categorías</legend><div class="check-list">${categorias.map(categoria=>`<label class="check-option"><input type="checkbox" name="categorias" value="${esc(categoria)}"><span>${esc(categoria)}</span></label>`).join('')}</div></fieldset>
        <p class="sub">Se asignará cada categoría seleccionada en todos los días marcados.</p>`}
    <label>Hora de inicio<input name="hora_inicio" type="time" value="${esc(horario?.hora_inicio?.slice(0,5)||'')}" required></label>
    <label>Hora de fin<input name="hora_fin" type="time" value="${esc(horario?.hora_fin?.slice(0,5)||'')}" required></label>
    <p id="horario-coach-error" class="empty" role="alert"></p>
    <div class="f"><button class="btn sec" type="button" id="cancelar-horario-coach">Cancelar</button><button class="btn" type="submit">Guardar horario</button></div></form>`;
  d.showModal();
  const form=d.querySelector('#form-horario-coach');
  d.querySelector('#cancelar-horario-coach').onclick=()=>d.close();
  form.onsubmit=async event=>{
    event.preventDefault();
    const valores=Object.fromEntries(new FormData(form));
    valores.coach_id=Number(valores.coach_id);
    let diasSeleccionados=[];
    let categoriasSeleccionadas=[];
    let endpoint='/horas-coach/horarios';
    let metodo='POST';
    let datos=valores;
    if(horario){
      valores.dia_semana=Number(valores.dia_semana);
      endpoint+=`/${horario.id}`;
      metodo='PUT';
    }else{
      diasSeleccionados=[...form.querySelectorAll('[name="dias_semana"]:checked')].map(input=>Number(input.value));
      categoriasSeleccionadas=[...form.querySelectorAll('[name="categorias"]:checked')].map(input=>input.value);
      if(!diasSeleccionados.length||!categoriasSeleccionadas.length){
        d.querySelector('#horario-coach-error').textContent='Selecciona al menos un día y una categoría.';
        return;
      }
      endpoint+='/masivos';
      datos={
        coach_id:valores.coach_id,
        dias_semana:diasSeleccionados,
        categorias:categoriasSeleccionadas,
        hora_inicio:valores.hora_inicio,
        hora_fin:valores.hora_fin,
      };
    }
    try{
      const resultado=await api(endpoint,metodo,datos);
      d.close();
      await load();
      render();
      if(!horario)alert(`Se asignaron ${resultado.length} horarios (${diasSeleccionados.length} días × ${categoriasSeleccionadas.length} categorías).`);
    }catch(error){d.querySelector('#horario-coach-error').textContent='No se pudo guardar el horario: '+error.message}
  };
}
function editarHorarioCoach(id){
  formularioHorarioCoach(S.horarios_coach.find(item=>item.id===id)||null);
}
async function eliminarHorarioCoach(id){
  if(!confirm('¿Eliminar este horario semanal?'))return;
  try{await api(`/horas-coach/horarios/${id}`,'DELETE');await load();render()}
  catch(error){alert('No se pudo eliminar el horario: '+error.message)}
}
function formularioHoraTrabajada(registro=null){
  const administrador=S.me.rol==='administrador';
  const sesionesDisponibles=S.sesiones.filter(sesion=>
    sesion.coach_id
    &&(administrador||sesion.coach_id===S.me.id)
    &&String(sesion.fecha_hora).slice(0,10)>=desdeHorasCoach
    &&String(sesion.fecha_hora).slice(0,10)<=hastaHorasCoach,
  );
  const sesionActual=registro?.sesion_id
    ?S.sesiones.find(sesion=>sesion.id===registro.sesion_id)
    :null;
  if(sesionActual&&!sesionesDisponibles.some(sesion=>sesion.id===sesionActual.id)){
    sesionesDisponibles.push(sesionActual);
  }
  const legacy=Boolean(registro&&!registro.sesion_id);
  if(!registro&&!sesionesDisponibles.length){
    return alert('No hay sesiones con coach asignado en este rango. Programa la sesión y asígnale un coach antes de registrar las horas.');
  }
  const opcionesSesiones=sesionesDisponibles.map(sesion=>{
    const fecha=String(sesion.fecha_hora).slice(0,10);
    const hora=String(sesion.fecha_hora).slice(11,16);
    const etiqueta=`${fecha} · ${hora} · ${sesion.categoria} · ${sesion.coach||'Coach'} · ${sesion.duracion_minutos||60} min`;
    return`<option value="${sesion.id}" data-fecha="${fecha}" data-categoria="${esc(sesion.categoria)}" data-coach="${sesion.coach_id}" data-hora="${hora}" data-duracion="${sesion.duracion_minutos||60}" ${sesion.id===registro?.sesion_id?'selected':''}>${esc(etiqueta)}</option>`;
  }).join('');
  const d=$('#d');
  d.innerHTML=`<form id="form-horas-trabajadas"><h3>${registro?'Editar':'Registrar'} horas trabajadas</h3>
    ${legacy?`${administrador?`<label>Coach<select name="coach_id" required>${(S.usuarios||[]).filter(usuario=>usuario.rol==='entrenador'&&usuario.activo).map(coach=>`<option value="${coach.id}" ${Number(registro.coach_id)===coach.id?'selected':''}>${g(coach,'username')}</option>`).join('')}</select></label>`:''}<label>Fecha<input name="fecha" type="date" value="${esc(registro.fecha)}" required></label><label>Categoría<input name="categoria" value="${esc(registro.categoria)}" required></label>`:`<label>Sesión programada<select name="sesion_id" required>${opcionesSesiones}</select></label><p class="sub">Las horas programadas, la categoría y el coach se toman de la sesión seleccionada.</p>`}
    <label>Hora de inicio<input name="hora_inicio" type="time" value="${esc(registro?.hora_inicio?.slice(0,5)||'')}" required></label>
    <label>Hora de fin<input name="hora_fin" type="time" value="${esc(registro?.hora_fin?.slice(0,5)||'')}" required></label>
    <label>Observaciones (opcional)<input name="observacion" maxlength="255" value="${esc(registro?.observacion||'')}"></label>
    <p id="registro-horas-error" class="empty" role="alert"></p>
    <div class="f"><button class="btn sec" type="button" id="cancelar-registro-horas">Cancelar</button><button class="btn" type="submit">${registro?'Guardar cambios':'Registrar horas'}</button></div></form>`;
  d.showModal();
  const form=d.querySelector('#form-horas-trabajadas');
  d.querySelector('#cancelar-registro-horas').onclick=()=>d.close();
  const selectorSesion=form.elements.sesion_id;
  const actualizarHorasProgramadas=()=>{
    const opcion=selectorSesion?.selectedOptions[0];
    if(!opcion||!opcion.value)return;
    const [hora,minuto]=opcion.dataset.hora.split(':').map(Number);
    const duracion=Number(opcion.dataset.duracion);
    const fin=(hora*60+minuto+duracion)%1440;
    if(!registro){
      form.elements.hora_inicio.value=opcion.dataset.hora;
      form.elements.hora_fin.value=`${String(Math.floor(fin/60)).padStart(2,'0')}:${String(fin%60).padStart(2,'0')}`;
    }
  };
  selectorSesion?.addEventListener('change',actualizarHorasProgramadas);
  if(!registro)actualizarHorasProgramadas();
  form.onsubmit=async event=>{
    event.preventDefault();
    const valores=Object.fromEntries(new FormData(form));
    if(legacy){
      if(administrador)valores.coach_id=Number(valores.coach_id);
    }else{
      const sesion=selectorSesion.selectedOptions[0];
      valores.sesion_id=Number(sesion.value);
      valores.coach_id=Number(sesion.dataset.coach);
      valores.fecha=sesion.dataset.fecha;
      valores.categoria=sesion.dataset.categoria;
    }
    try{
      await api(registro?`/horas-coach/trabajos/${registro.id}`:'/horas-coach/trabajos',registro?'PUT':'POST',valores);
      d.close();
      await load();
      render();
    }catch(error){d.querySelector('#registro-horas-error').textContent='No se pudo guardar el registro: '+error.message}
  };
}
function editarHorasTrabajadas(id){
  formularioHoraTrabajada(S.horas_trabajadas.find(item=>item.id===id)||null);
}

async function eliminarPlan(id){
  if(!confirm('¿Eliminar este plan? Solo se puede si ninguna membresía lo usa.'))return;
  try{w();await api(RUTAS.pl+id,'DELETE');await load();render()}catch(x){alert('No se pudo eliminar: '+x.message)}
}
async function cambiarEstadoPlan(id,activo){
  const seleccionado=S.pl.find(item=>item.id===id);
  if(!seleccionado)return;
  const accion=activo?'activar':'desactivar';
  const aclaracion=activo?'':' Las membresías existentes no se modificarán.';
  if(!confirm(`¿Deseas ${accion} el plan "${g(seleccionado,'nombre')}"?${aclaracion}`))return;
  try{
    w();
    await api(`${RUTAS.pl}${id}/estado`,'PATCH',{activo});
    await load();
    render();
  }catch(error){
    alert(`No se pudo ${accion} el plan: ${error.message}`);
  }
}

const limpia=b=>Object.fromEntries(Object.entries(b).filter(([,x])=>x!==''&&x!==undefined));
const puedeEditar=()=>EDITORES.includes(g(S.me,'rol'));
const evs=id=>(S.ev||[]).filter(e=>e.alumno_id==id).sort((a,b)=>String(a.fecha).localeCompare(String(b.fecha))||a.id-b.id);
const medidasPorAlumno=id=>(S.medidas||[]).filter(m=>m.alumno_id==id).sort((a,b)=>String(a.fecha).localeCompare(String(b.fecha))||a.id-b.id);
const prom=e=>SK.reduce((t,[k])=>t+(+e[k]||0),0)/SK.length;
const dl=d=>d>0?' ▲ +'+d:d<0?' ▼ '+d:'';
function rend(id){
  if(S.ev===null)return'<p class="empty">El módulo de evaluaciones aún no está activo en el servidor.</p>';
  const l=evs(id);if(!l.length)return'<p class="empty">Aún no hay evaluaciones. Registra la primera con “Nueva evaluación”.</p>';
  const u=l[l.length-1],a=l[l.length-2],promedio=prom(u),nivel=nivelRendimiento(promedio),W=300,H=70,pts=l.map(prom),xy=pts.map((v,i)=>[pts.length>1?i*W/(pts.length-1):W/2,H-v/100*H]);
  return`<p class="sub" style="margin-bottom:0">Última evaluación el ${g(u,'fecha')} · promedio ${promedio.toFixed(1)}/100${a?dl(+(promedio-prom(a)).toFixed(1)):''}</p>
  <p><span class="p ${nivel.clase}">${nivel.nombre}</span></p>
  <svg viewBox="0 0 ${W} ${H}" style="width:100%;height:90px;overflow:visible;margin:10px 0"><polyline fill="none" stroke="var(--b)" stroke-width="3" points="${xy.map(p=>p.join(',')).join(' ')}"/>${xy.map(p=>`<circle cx="${p[0]}" cy="${p[1]}" r="4" fill="var(--y)"/>`).join('')}</svg>
  ${SK.map(([k,t])=>bar(t,u[k],u[k]+'/100'+(a?dl(u[k]-a[k]):''))).join('')}
  ${u.observaciones?`<p class="sub" style="margin-top:12px">${g(u,'observaciones')}</p>`:''}`;
}
const NIVELES_RENDIMIENTO=[
  {nombre:'Inicial',rango:'9–39',limite:40,clase:'e'},
  {nombre:'Básico',rango:'40–59',limite:60,clase:'w'},
  {nombre:'Intermedio',rango:'60–79',limite:80,clase:'w'},
  {nombre:'Avanzado',rango:'80–89',limite:90,clase:'ok'},
  {nombre:'Excelente',rango:'90–100',limite:Infinity,clase:'ok'},
];
function nivelRendimiento(promedio){
  return NIVELES_RENDIMIENTO.find(nivel=>promedio<nivel.limite)||NIVELES_RENDIMIENTO.at(-1);
}
function graficoHexagonal(evaluacion){
  const W=480,H=240,cx=240,cy=120,radio=74,radioEtiquetas=102;
  const habilidades=SK.map(([clave,nombre],indice)=>{
    const angulo=(-90+indice*60)*Math.PI/180;
    const valor=Math.min(100,Math.max(0,Number(evaluacion[clave])||0));
    const punto=(distancia)=>({
      x:cx+Math.cos(angulo)*distancia,
      y:cy+Math.sin(angulo)*distancia,
    });
    const etiqueta=punto(radioEtiquetas);
    return{
      nombre,
      valor,
      x:cx+Math.cos(angulo)*radio*valor/100,
      y:cy+Math.sin(angulo)*radio*valor/100,
      eje:punto(radio),
      etiqueta,
      ancla:Math.cos(angulo)>.15?'start':Math.cos(angulo)<-.15?'end':'middle',
    };
  });
  const poligono=nivel=>habilidades.map((_,indice)=>{
    const angulo=(-90+indice*60)*Math.PI/180;
    return`${cx+Math.cos(angulo)*radio*nivel/100},${cy+Math.sin(angulo)*radio*nivel/100}`;
  }).join(' ');
  const valores=habilidades.map(habilidad=>`${habilidad.nombre}: ${habilidad.valor.toFixed(1)} de 100`).join(', ');
  return`<svg class="radar-chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="Rendimiento por habilidad: ${valores}">
    <title>Gráfico hexagonal del rendimiento</title>
    ${[25,50,75,100].map(nivel=>`<polygon class="radar-grid" points="${poligono(nivel)}"/>`).join('')}
    ${habilidades.map(habilidad=>`<line class="radar-axis" x1="${cx}" y1="${cy}" x2="${habilidad.eje.x}" y2="${habilidad.eje.y}"/>`).join('')}
    <polygon class="radar-area" points="${habilidades.map(habilidad=>`${habilidad.x},${habilidad.y}`).join(' ')}"/>
    ${habilidades.map(habilidad=>`<circle class="radar-point" cx="${habilidad.x}" cy="${habilidad.y}" r="4"><title>${habilidad.nombre}: ${habilidad.valor.toFixed(1)}/100</title></circle>`).join('')}
    ${habilidades.map(habilidad=>`<text class="radar-label" x="${habilidad.etiqueta.x}" y="${habilidad.etiqueta.y}" text-anchor="${habilidad.ancla}" dominant-baseline="middle">${habilidad.nombre}</text>`).join('')}
  </svg>`;
}
function graficoIngresosDashboard(){
  const meses=Array.from({length:6},(_,indice)=>{
    const fecha=new Date();
    fecha.setDate(1);
    fecha.setMonth(fecha.getMonth()-5+indice);
    const clave=`${fecha.getFullYear()}-${String(fecha.getMonth()+1).padStart(2,'0')}`;
    return{
      clave,
      fecha,
      nombre:new Intl.DateTimeFormat('es-CO',{month:'short'}).format(fecha).replace(/\.$/,''),
      total:S.pa.filter(p=>mes(p)===clave).reduce((suma,pago)=>suma+monto(pago),0),
    };
  });
  const maximo=Math.max(...meses.map(item=>item.total),1);
  const total=meses.reduce((suma,item)=>suma+item.total,0);
  const descripcion=meses.map(item=>`${item.nombre} ${item.fecha.getFullYear()}: ${$$(item.total)}`).join('; ');
  return`<section class="card dashboard-chart-card dashboard-income-chart">
    <div class="section-heading"><div><p class="eyebrow">FINANZAS</p><h2>Ingresos · 6 meses</h2></div><span class="chart-summary"><b>${$$(total)}</b><small>Total</small></span></div>
    <div class="income-chart" role="img" aria-label="Ingresos de los últimos seis meses: ${descripcion}">
      ${meses.map((item,indice)=>`<div class="income-chart-column"><span class="income-chart-track"><i class="${indice===meses.length-1?'is-current':''} ${item.total?'':'is-zero'}" style="--bar-height:${item.total?Math.max(7,item.total/maximo*100):3}%" title="${item.nombre} ${item.fecha.getFullYear()}: ${$$(item.total)}"></i></span><b>${item.nombre}</b></div>`).join('')}
    </div>
  </section>`;
}
function graficoAsistenciaDashboard(){
  const total=S.as.length;
  const presentes=S.as.filter(item=>item.presente!==false).length;
  const ausencias=total-presentes;
  const porcentaje=total?pctAs(S.as):0;
  return`<section class="card dashboard-chart-card dashboard-attendance-chart">
    <div class="section-heading"><div><p class="eyebrow">ASISTENCIA</p><h2>Registro del plantel</h2></div><span class="dashboard-count">${total}</span></div>
    <div class="attendance-chart">
      <div class="attendance-donut ${total?'':'is-empty'}" style="--attendance-percent:${porcentaje}%" role="img" aria-label="${total?`Asistencia registrada: ${porcentaje}%`:'Sin registros de asistencia'}"><div><b>${total?`${porcentaje}%`:'—'}</b><span>${total?'asistió':'sin datos'}</span></div></div>
      <div class="attendance-legend"><div><i class="is-present"></i><span>Asistieron</span><b>${presentes}</b></div><div><i class="is-absent"></i><span>Ausencias</span><b>${ausencias}</b></div></div>
    </div>
  </section>`;
}
function rendBase(){
  const u=S.al.filter(act).map(a=>evs(a.id).pop()).filter(Boolean);if(!u.length)return'';
  const promedios=Object.fromEntries(SK.map(([clave])=>[
    clave,
    u.reduce((total,evaluacion)=>total+(+evaluacion[clave]||0),0)/u.length,
  ]));
  return`<div class="card dashboard-performance"><div class="section-heading"><div><p class="eyebrow">RENDIMIENTO</p><h2>Habilidades del plantel</h2></div></div>${graficoHexagonal(promedios)}
  <h2>Niveles de rendimiento</h2><div class="nivel-grid">${NIVELES_RENDIMIENTO.map(n=>`<div class="nivel-item"><span class="p ${n.clase}">${n.nombre}</span><strong>${n.rango}</strong></div>`).join('')}</div></div>`;
}
function panelRendimiento(asistencias,evaluaciones,alumnoId){
  const ultima=evaluaciones.at(-1),anterior=evaluaciones.at(-2);
  const evaluacionSeleccionada=evaluaciones.find(item=>item.id===evaluacionPorAlumno.get(alumnoId))||ultima;
  const promedio=ultima?prom(ultima):null;
  const nivel=promedio===null?null:nivelRendimiento(promedio);
  const cambio=ultima&&anterior?+(prom(ultima)-prom(anterior)).toFixed(1):null;
  const cambioTexto=cambio===null?'Sin evaluación anterior':`${cambio>0?'+':''}${cambio.toFixed(1)} puntos`;
  const historial=evaluaciones.slice(-8);
  const W=520,H=150,padding=18;
  const puntos=historial.map((item,index)=>{
    const x=historial.length===1?W/2:padding+index*(W-padding*2)/(historial.length-1);
    return{x,y:H-padding-(prom(item)/100)*(H-padding*2),fecha:g(item,'fecha'),valor:prom(item)};
  });
  const polyline=puntos.map(punto=>`${punto.x},${punto.y}`).join(' ');
  const datosSkills=evaluacionSeleccionada?SK.map(([clave,nombre])=>{
    const valor=Math.min(100,Math.max(9,+evaluacionSeleccionada[clave]||0));
    return`<article class="skill-card"><div><span>${nombre}</span><b>${valor.toFixed(1)}<small>/100</small></b></div><div class="skill-meter"><i style="width:${valor}%"></i></div></article>`;
  }).join(''):'<p class="empty">Las habilidades aparecerán después de la primera evaluación.</p>';
  const opcionesEvaluacion=[...evaluaciones].reverse().map(evaluacion=>{
    const etiqueta=`${g(evaluacion,'fecha')} · ${prom(evaluacion).toFixed(1)}/100`;
    return`<option value="${evaluacion.id}" ${evaluacion.id===evaluacionSeleccionada?.id?'selected':''}>${esc(etiqueta)}</option>`;
  }).join('');
  return`<section class="performance-board">
    <div class="performance-stats">
      <article class="performance-score"><span>Último promedio</span><strong>${promedio===null?'—':promedio.toFixed(1)}<small>${promedio===null?'':'/100'}</small></strong><span>${nivel?.nombre||'Pendiente de evaluación'}</span></article>
      <button type="button" class="performance-stat attendance-trigger" onclick="toggleAsistenciaPortal(${alumnoId})" aria-expanded="${asistenciasExpandido.has(alumnoId)}" aria-controls="asistencia-detalle-${alumnoId}"><span>Asistencia · ver detalle</span><strong>${pctAs(asistencias)}%</strong><small>${asistencias.filter(item=>item.presente!==false).length} asistió · ${asistencias.filter(item=>item.presente===false).length} faltó</small></button>
      <article class="performance-stat"><span>Evaluaciones</span><strong>${evaluaciones.length}</strong><small>Registradas</small></article>
      <article class="performance-stat"><span>Progreso reciente</span><strong>${cambio===null?'—':`${cambio>0?'+':''}${cambio.toFixed(1)}`}</strong><small>${cambioTexto}</small></article>
    </div>
    <div class="performance-columns">
      <section class="card performance-chart"><div class="section-heading"><div><p class="eyebrow">PROGRESO</p><h2>Evolución del rendimiento</h2></div></div>
        ${historial.length?`<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Evolución del promedio de las últimas evaluaciones">
          ${[0,1,2,3].map(n=>`<line x1="${padding}" y1="${padding+n*(H-padding*2)/3}" x2="${W-padding}" y2="${padding+n*(H-padding*2)/3}" class="chart-grid"/>`).join('')}
          <polyline fill="none" stroke="var(--b)" stroke-width="4" stroke-linecap="round" stroke-linejoin="round" points="${polyline}"/>
          ${puntos.map(punto=>`<circle cx="${punto.x}" cy="${punto.y}" r="5" class="chart-point"><title>${punto.fecha}: ${punto.valor.toFixed(1)}/100</title></circle>`).join('')}
        </svg><div class="chart-dates"><span>${g(historial[0],'fecha')}</span><span>${g(historial.at(-1),'fecha')}</span></div>`:'<p class="empty">El gráfico se completará después de la primera evaluación.</p>'}
      </section>
      <section class="card"><div class="section-heading"><div><p class="eyebrow">EVALUACIONES</p><h2>Detalle por fecha</h2></div></div>
        ${evaluaciones.length?`<label class="evaluation-picker">Seleccionar evaluación<select aria-label="Seleccionar evaluación" onchange="seleccionarEvaluacion(${alumnoId},this.value)">${opcionesEvaluacion}</select></label>
          ${graficoHexagonal(evaluacionSeleccionada)}
          <div class="skill-grid">${datosSkills}</div>
          ${evaluacionSeleccionada?.observaciones?`<p class="performance-note"><b>Observaciones del entrenador</b><br>${esc(evaluacionSeleccionada.observaciones)}</p>`:'<p class="sub evaluation-no-notes">Sin observaciones para esta evaluación.</p>'}`
          :'<p class="empty">Las evaluaciones aparecerán aquí cuando se registre la primera.</p>'}
      </section>
    </div>
  </section>`;
}
function nuevaEval(id){
  F('Nueva evaluación · '+nom(S.al.find(x=>x.id==id)),[{n:'fecha',l:'Fecha',t:'date',v:hoy()},...SK.map(([k,t])=>({n:k,l:t+' (9 a 100)',t:'number',v:50,x:'min=9 max=100'})),{n:'observaciones',l:'Observaciones',r:0}],
    v=>post('ev',{alumno_id:id,fecha:v.fecha,...Object.fromEntries(SK.map(([k])=>[k,+v[k]])),observaciones:v.observaciones}));
}
function nuevaMedida(id){
  F('Medición antropométrica · '+nom(S.al.find(x=>x.id==id)),[
    {n:'fecha',l:'Fecha',t:'date',v:hoy()},
    {n:'estatura_cm',l:'Estatura (cm)',t:'number',v:'',x:'min=1 max=300 step=0.1'},
    {n:'peso_kg',l:'Peso (kg)',t:'number',v:'',x:'min=1 max=400 step=0.1'},
    {n:'masa_grasa_pct',l:'Masa grasa (%)',t:'number',v:'',x:'min=0 max=100 step=0.1'},
    {n:'observaciones',l:'Observaciones',r:0},
  ],async v=>{
    await api('/evaluaciones/antropometricas','POST',{
      alumno_id:id,
      fecha:v.fecha,
      estatura_cm:Number(v.estatura_cm),
      peso_kg:Number(v.peso_kg),
      masa_grasa_pct:Number(v.masa_grasa_pct),
      observaciones:v.observaciones,
    });
    await load();
    render();
  });
}
function pagarObligacion(suscripcionId, medioPago='NEQUI'){
  const obligacion=S.obligaciones.find(item=>item.suscripcion_id===suscripcionId);
  if(!obligacion)return;
  if(!METODOS.includes(medioPago))return alert('Selecciona NEQUI o DAVIPLATA como medio de pago.');
  const saldo=Number(obligacion.saldo_pendiente)||0;
  const recargo=Number(obligacion.recargo_extemporaneo)||0;
  const pagoExtemporaneo=recargo>0||String(obligacion.fecha_fin)<hoy();
  const d=$('#d');
  d.innerHTML=`<form id="form-solicitud-pago" enctype="multipart/form-data">
    <h3>Reportar pago · ${medioPago}</h3>
    <p class="sub">${g(obligacion,'alumno')} · ${g(obligacion,'plan')}</p>
    <div class="card"><b>Pago electrónico</b>
      <p>Envía el pago por NEQUI o DAVIPLATA al número <b>${esc(numeroPago())}</b>. Después de pagar, adjunta el soporte.</p>
      ${recargo?`<p>Recargo extemporáneo: <b>${$$(recargo)}</b></p>`:''}
    </div>
    <p>Saldo pendiente: <b>${$$(saldo)}</b></p>
    <label>Monto pagado<input name="monto" type="number" min="${pagoExtemporaneo?saldo:0.01}" max="${saldo}" step="0.01" value="${saldo.toFixed(2)}" ${pagoExtemporaneo?'readonly':''} required></label>
    <label>Referencia / número de operación (opcional)<input name="referencia" maxlength="100"></label>
    <label>Comprobante PDF, PNG o JPEG (máximo 5 MB)<input name="comprobante" type="file" accept=".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg" required></label>
    <p class="sub">El pago queda pendiente hasta que administración verifique el soporte. Si está vencido, el sistema exige el saldo completo con el recargo.</p>
    <p id="solicitud-pago-error" class="empty" role="alert"></p>
    <div class="f"><button class="btn sec" value="x" formnovalidate>Cancelar</button><button class="btn" value="ok">Enviar comprobante</button></div>
  </form>`;
  d.showModal();
  const form=d.querySelector('#form-solicitud-pago');
  form.onsubmit=async event=>{
    event.preventDefault();
    if(event.submitter.value!=='ok')return d.close();
    const archivo=form.elements.comprobante.files[0];
    if(!archivo)return;
    if(archivo.size>5*1024*1024){
      d.querySelector('#solicitud-pago-error').textContent='El comprobante supera el límite de 5 MB.';
      return;
    }
    const data=new FormData(form);
    data.append('suscripcion_id',String(suscripcionId));
    data.append('medio_pago',medioPago);
    try{
      const response=await fetch('/portal/solicitudes-pago',{
        method:'POST',
        headers:tok()?{Authorization:'Bearer '+tok()}:{},
        body:data,
      });
      const body=await response.json().catch(()=>({}));
      if(!response.ok)throw new Error(typeof body.detail==='string'?body.detail:'Error '+response.status);
      await load();
      d.close();
      render();
      alert(body.mensaje||'Comprobante enviado para revisión.');
    }catch(error){
      d.querySelector('#solicitud-pago-error').textContent='No se pudo enviar: '+error.message;
    }
  };
}
async function descargarReporte(alumnoId=null){
  try{
    const url='/reportes/exportar-excel'+(alumnoId?`?alumno_id=${encodeURIComponent(alumnoId)}`:'');
    const response=await fetch(url,{headers:tok()?{Authorization:'Bearer '+tok()}:{}})
    if(!response.ok){
      const body=await response.json().catch(()=>({}));
      throw new Error(body.detail||'Error '+response.status);
    }
    const archivo=URL.createObjectURL(await response.blob())
    const link=document.createElement('a')
    link.href=archivo
    link.download=alumnoId?`reporte_deportista_${alumnoId}.xlsx`:'reporte_consolidado_fvc.xlsx'
    document.body.append(link)
    link.click()
    link.remove()
    setTimeout(()=>URL.revokeObjectURL(archivo),1000)
  }catch(error){alert('No se pudo descargar el reporte: '+error.message)}
}
function formularioMovimiento(movimiento=null,tipoInicial='Ingreso'){
  const editando=Boolean(movimiento);
  const tipoSeleccionado=movimiento?.tipo||tipoInicial;
  const tipoFijo=editando&&(movimiento.pago_id!=null||movimiento.solicitud_kit_id!=null);
  const notaOrigen=movimiento?.pago_id!=null
    ?'<p class="sub">Al guardar se actualizarán también el pago y su registro financiero. Los pagos Wompi confirmados están protegidos.</p>'
    :movimiento?.solicitud_kit_id!=null
      ?'<p class="sub">Al guardar se actualizarán también el valor y la referencia de la compra de kit.</p>'
      :'';
  const categoriasIngreso=[
    'Ingresos de actividades ordinarias',
    'Otros ingresos',
  ];
  const categoriasGasto=[
    'Costos de ventas y operación',
    'Gastos de administración y ventas',
    'Gastos financieros y otros',
  ];
  const d=$('#d');
  d.innerHTML=`<form id="form-movimiento"><h3>${editando?'Editar movimiento':'Registrar ingreso o gasto'}</h3>
    ${notaOrigen}
    <label>Tipo<select name="${tipoFijo?'tipo_visual':'tipo'}" ${tipoFijo?'disabled':''}><option value="Ingreso" ${tipoSeleccionado==='Ingreso'?'selected':''}>Ingreso</option><option value="Gasto" ${tipoSeleccionado==='Gasto'?'selected':''}>Gasto</option></select></label>
    ${tipoFijo?`<input type="hidden" name="tipo" value="${esc(tipoSeleccionado)}">`:''}
    <label>Categoría<select name="categoria"></select></label>
    <label>Concepto<input name="concepto" maxlength="160" value="${esc(movimiento?.concepto||'')}" required></label>
    <label>Valor<input name="monto" type="number" min="0.01" step="0.01" value="${movimiento?.monto||''}" required></label>
    <label>Fecha<input name="fecha" type="date" value="${esc(movimiento?.fecha||hoy())}" required></label>
    <label>Referencia (opcional)<input name="referencia" maxlength="100" value="${esc(movimiento?.referencia||'')}"></label>
    <p id="movimiento-error" class="empty" role="alert"></p>
    <div class="f"><button class="btn sec" value="x" formnovalidate>Cancelar</button><button class="btn" value="ok">${editando?'Guardar cambios':'Guardar'}</button></div>
  </form>`;
  d.showModal();
  const form=d.querySelector('#form-movimiento');
  const actualizarCategorias=(categoriaSeleccionada='')=>{
    const valores=form.elements.tipo.value==='Ingreso'?categoriasIngreso:categoriasGasto;
    form.elements.categoria.innerHTML=valores.map(item=>`<option value="${esc(item)}">${esc(item)}</option>`).join('');
    form.elements.categoria.value=valores.includes(categoriaSeleccionada)?categoriaSeleccionada:valores[0];
  };
  form.elements.tipo.onchange=()=>actualizarCategorias();
  actualizarCategorias(movimiento?.categoria||'');
  form.onsubmit=async event=>{
    event.preventDefault();
    if(event.submitter.value!=='ok')return d.close();
    const data=new FormData(form);
    try{
      await api(editando?`/finanzas/movimientos/${movimiento.id}`:'/finanzas/movimientos',editando?'PUT':'POST',{
        tipo:data.get('tipo'),
        categoria:data.get('categoria'),
        concepto:data.get('concepto').trim(),
        monto:Number(data.get('monto')),
        fecha:data.get('fecha'),
        referencia:data.get('referencia').trim()||null,
      });
      await load();
      d.close();
      render();
    }catch(error){
      d.querySelector('#movimiento-error').textContent=`No se pudo ${editando?'actualizar':'guardar'}: `+error.message;
    }
  };
}
function nuevoMovimiento(tipo='Ingreso'){
  formularioMovimiento(null,tipo==='Gasto'?'Gasto':'Ingreso');
}
function editarMovimiento(id){
  const movimiento=S.movimientos_financieros.find(item=>item.id===id);
  if(!movimiento)return;
  if(movimiento.bloqueado){
    alert('Los pagos confirmados por Wompi están protegidos y no se pueden editar.');
    return;
  }
  formularioMovimiento(movimiento);
}
async function eliminarMovimiento(id){
  const movimiento=S.movimientos_financieros.find(item=>item.id===id);
  if(movimiento?.bloqueado){
    alert('Los pagos confirmados por Wompi están protegidos y no se pueden eliminar.');
    return;
  }
  const mensaje=movimiento?.pago_id!=null
    ?'¿Eliminar también el pago asociado? Si proviene de una solicitud de soporte, volverá a Pendiente.'
    :movimiento?.solicitud_kit_id!=null
      ?'¿Eliminar este registro financiero? La solicitud y la entrega del kit se conservarán.'
      :'¿Eliminar este movimiento manual?';
  if(!confirm(mensaje))return;
  try{await api(`/finanzas/movimientos/${id}`,'DELETE');await load();render()}
  catch(error){alert('No se pudo eliminar: '+error.message)}
}
async function abrirArchivoProtegido(ruta){
  const ventana=window.open('','_blank');
  if(!ventana)return alert('Permite ventanas emergentes para abrir el archivo.');
  try{
    const response=await fetch(ruta,{headers:{Authorization:'Bearer '+tok()}});
    if(!response.ok)throw new Error('No se pudo abrir el archivo (HTTP '+response.status+').');
    const archivo=URL.createObjectURL(await response.blob());
    ventana.location.href=archivo;
    setTimeout(()=>URL.revokeObjectURL(archivo),60000);
  }catch(error){
    ventana.close();
    alert(error.message);
  }
}
const verComprobantePropio=id=>abrirArchivoProtegido(`/portal/mis-solicitudes-pago/${id}/comprobante`);
const verReciboPortal=id=>abrirArchivoProtegido(`/portal/mis-pagos/${id}/recibo`);
const contenidoVisibleKit=kit=>String(kit?.contenido||'').trim()
  ?`<div class="kit-content"><b>Descripción</b><p>${esc(kit.contenido.trim())}</p></div>`
  :'<div class="kit-content"><b>Descripción por confirmar</b><p>Consulta con administración para conocer los detalles del producto.</p></div>';
const numeroPago=()=>S.configuracion_pago?.numero_pago||'3143449998';
const imagenProductoKit=kit=>`<div class="kit-image-frame">${kit?.tiene_imagen
  ?`<span class="kit-image-placeholder">Cargando imagen…</span><img data-product-image-url="/kits/productos/${kit.id}/imagen" alt="${esc(g(kit,'nombre'))}" hidden><button type="button" class="kit-image-zoom" onclick="ampliarImagenKit(this)" aria-label="Ampliar imagen de ${esc(g(kit,'nombre'))}">Ampliar imagen</button>`
  :'<span class="kit-image-placeholder">Sin imagen</span>'}</div>`;
function ampliarImagenKit(boton){
  const imagen=boton.closest('.kit-image-frame')?.querySelector('img');
  const dialog=$('#kit-image-preview');
  const vista=dialog?.querySelector('img');
  if(!imagen||imagen.hidden||!imagen.src||!vista)return;
  vista.src=imagen.src;
  vista.alt=imagen.alt;
  dialog.showModal();
}
function solicitarKit(alumnoId=null){
  const disponibles=(S.kits||[]).filter(kit=>kit.activo&&Number(kit.precio)>0);
  if(!disponibles.length)return alert('Los kits y accesorios todavía no están disponibles para compra.');
  if(!S.al.length)return alert('No hay deportistas vinculados a esta cuenta.');
  const alumnoSeleccionado=S.al.find(alumno=>alumno.id===Number(alumnoId))||S.al[0];
  const tipoSugerido=alumnoSeleccionado.sexo==='Masculino'?'Mas':alumnoSeleccionado.sexo==='Femenino'?'Fem':null;
  const tipoSeleccionado=(disponibles.find(kit=>kit.tipo===tipoSugerido)
    ||disponibles.find(kit=>kit.categoria_producto==='Kit')
    ||disponibles[0]).tipo;
  const d=$('#d');
  d.innerHTML=`<form id="form-solicitud-kit" enctype="multipart/form-data">
    <h3>Comprar kit o accesorio</h3>
    <label>Deportista<select name="alumno_id" required>${S.al.map(a=>`<option value="${a.id}" ${a.id===alumnoSeleccionado.id?'selected':''}>${nom(a)}</option>`).join('')}</select></label>
    <label>Producto<select name="tipo" required>${disponibles.map(kit=>`<option value="${esc(kit.tipo)}" ${kit.tipo===tipoSeleccionado?'selected':''}>${esc(kit.nombre)} · ${$$(kit.precio)}</option>`).join('')}</select></label>
    <div id="imagen-kit-seleccionado">${imagenProductoKit(disponibles.find(kit=>kit.tipo===tipoSeleccionado)||disponibles[0])}</div>
    <div id="contenido-kit-seleccionado">${contenidoVisibleKit(disponibles.find(kit=>kit.tipo===tipoSeleccionado)||disponibles[0])}</div>
    <label>Talla (opcional)<input name="talla" maxlength="20" placeholder="Ej. 12, S, M, L"></label>
    <label>Medio de pago<select name="medio_pago" required><option value="NEQUI">NEQUI</option><option value="DAVIPLATA">DAVIPLATA</option></select></label>
    <div class="card"><b>Pago electrónico</b><p>Realiza el pago al número <b>${esc(numeroPago())}</b> y adjunta el comprobante.</p></div>
    <label>Referencia / número de operación<input name="referencia" maxlength="100"></label>
    <label>Comprobante PDF, PNG o JPEG (máximo 5 MB)<input name="comprobante" type="file" accept=".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg" required></label>
    <p id="solicitud-kit-error" class="empty" role="alert"></p>
    <div class="f"><button class="btn sec" type="button" id="cancelar-solicitud-kit">Cancelar</button><button class="btn" type="submit">Enviar compra</button></div>
  </form>`;
  d.showModal();
  const form=d.querySelector('#form-solicitud-kit');
  form.elements.tipo.onchange=()=>{
    const kit=disponibles.find(item=>item.tipo===form.elements.tipo.value);
    d.querySelector('#imagen-kit-seleccionado').innerHTML=imagenProductoKit(kit);
    d.querySelector('#contenido-kit-seleccionado').innerHTML=contenidoVisibleKit(kit);
  };
  d.querySelector('#cancelar-solicitud-kit').onclick=()=>d.close();
  form.onsubmit=async event=>{
    event.preventDefault();
    const archivo=form.elements.comprobante.files[0];
    if(!archivo)return;
    if(archivo.size>5*1024*1024){
      d.querySelector('#solicitud-kit-error').textContent='El comprobante supera el límite de 5 MB.';
      return;
    }
    try{
      w();
      const response=await fetch('/kits/solicitudes',{
        method:'POST',
        headers:tok()?{Authorization:'Bearer '+tok()}:{},
        body:new FormData(form),
      });
      const body=await response.json().catch(()=>({}));
      if(!response.ok)throw new Error(body.detail||'Error '+response.status);
      await load();
      d.close();
      render();
      alert(body.mensaje||'Solicitud de compra enviada.');
    }catch(error){
      d.querySelector('#solicitud-kit-error').textContent='No se pudo enviar la solicitud: '+error.message;
    }
  };
}
const productoKitDatos=valores=>({
  nombre:valores.nombre.trim(),
  categoria_producto:valores.categoria_producto,
  contenido:valores.contenido.trim()||null,
  precio:Number(valores.precio),
  activo:valores.activo==='true',
});
function nuevoProductoKit(){
  F('Agregar kit o accesorio',[
    {n:'nombre',l:'Nombre del producto'},
    {n:'categoria_producto',l:'Tipo de producto',o:[['Kit','Kit'],['Accesorio','Accesorio']]},
    {n:'contenido',l:'Descripción o contenido (opcional)',r:0,x:'maxlength="1000"'},
    {n:'precio',l:'Precio',t:'number',v:0,x:'min=0 step=0.01'},
    {n:'activo',l:'Disponibilidad',o:[['true','Disponible'],['false','No disponible']],v:'true'},
  ],async valores=>{
    await api('/kits/productos','POST',productoKitDatos(valores));
    await load();
  });
}
function editarProductoKit(id){
  const kit=S.kits.find(item=>item.id===id);
  if(!kit)return;
  F('Editar '+g(kit,'nombre'),[
    {n:'nombre',l:'Nombre del producto',v:kit.nombre},
    {n:'categoria_producto',l:'Tipo de producto',o:[['Kit','Kit'],['Accesorio','Accesorio']],v:kit.categoria_producto||'Kit'},
    {n:'contenido',l:'Descripción o contenido (opcional)',v:kit.contenido||'',r:0,x:'maxlength="1000"'},
    {n:'precio',l:'Precio',t:'number',v:kit.precio,x:'min=0 step=0.01'},
    {n:'activo',l:'Disponibilidad',o:[['true','Disponible'],['false','No disponible']],v:String(kit.activo)},
  ],async valores=>{
    await api(`/kits/productos/${id}`,'PUT',productoKitDatos(valores));
    await load();
  });
}
function editarPrecioKit(tipo){
  const kit=S.kits.find(item=>item.tipo===tipo);
  if(kit)editarProductoKit(kit.id);
}
function subirImagenProducto(id){
  const kit=S.kits.find(item=>item.id===id);
  if(!kit)return;
  const d=$('#d');
  d.innerHTML=`<form id="form-imagen-producto" enctype="multipart/form-data">
    <h3>Imagen · ${esc(g(kit,'nombre'))}</h3>
    ${imagenProductoKit(kit)}
    <label>Imagen PNG, JPEG o WebP (máximo 3 MB)<input name="archivo" type="file" accept=".png,.jpg,.jpeg,.webp,image/png,image/jpeg,image/webp" required></label>
    <p id="imagen-producto-error" class="empty" role="alert"></p>
    <div class="f"><button class="btn sec" type="button" id="cancelar-imagen-producto">Cancelar</button><button class="btn" type="submit">Guardar imagen</button></div>
  </form>`;
  d.showModal();
  const form=d.querySelector('#form-imagen-producto');
  d.querySelector('#cancelar-imagen-producto').onclick=()=>d.close();
  form.onsubmit=async event=>{
    event.preventDefault();
    const archivo=form.elements.archivo.files[0];
    if(!archivo)return;
    if(archivo.size>3*1024*1024){
      d.querySelector('#imagen-producto-error').textContent='La imagen supera el límite de 3 MB.';
      return;
    }
    try{
      w();
      const response=await fetch(`/kits/productos/${id}/imagen`,{
        method:'POST',
        headers:tok()?{Authorization:'Bearer '+tok()}:{},
        body:new FormData(form),
      });
      const body=await response.json().catch(()=>({}));
      if(response.status===401){salir();return}
      if(!response.ok)throw new Error(body.detail||'Error '+response.status);
      await load();
      d.close();
      render();
    }catch(error){
      d.querySelector('#imagen-producto-error').textContent='No se pudo guardar la imagen: '+error.message;
    }
  };
}
async function eliminarImagenProducto(id){
  if(!confirm('¿Quitar la imagen de este producto?'))return;
  try{
    await api(`/kits/productos/${id}/imagen`,'DELETE');
    await load();
    render();
  }catch(error){alert('No se pudo quitar la imagen: '+error.message)}
}
async function eliminarProductoKit(id){
  const kit=S.kits.find(item=>item.id===id);
  if(!kit||!confirm(`¿Eliminar "${g(kit,'nombre')}"? No se puede borrar si tiene compras registradas.`))return;
  try{
    await api(`/kits/productos/${id}`,'DELETE');
    await load();
    render();
  }catch(error){alert('No se pudo eliminar el producto: '+error.message)}
}
async function revisarSolicitudKit(id,aprobar){
  const anteriores=S.solicitudes_kit;
  const solicitud=anteriores.find(item=>item.id===id);
  if(!solicitud)return;
  let observacion='';
  if(!aprobar){
    observacion=prompt('Motivo del rechazo:');
    if(observacion===null)return;
  }else if(!confirm('¿Confirmar el pago y registrar la venta del kit en ingresos?'))return;
  S.solicitudes_kit=anteriores.filter(item=>item.id!==id);
  render();
  try{
    if(!aprobar){
      const datos=new FormData();
      datos.append('observacion',observacion);
      const response=await fetch(`/kits/solicitudes/${id}/rechazar`,{
        method:'POST',
        headers:tok()?{Authorization:'Bearer '+tok()}:{},
        body:datos,
      });
      const body=await response.json().catch(()=>({}));
      if(!response.ok)throw new Error(body.detail||'Error '+response.status);
    }else{
      await api(`/kits/solicitudes/${id}/aprobar`,'POST');
    }
    await load();
    render();
  }catch(error){
    S.solicitudes_kit=anteriores;
    render();
    alert(`No se pudo ${aprobar?'aprobar':'rechazar'} la compra: ${error.message}`);
  }
}
async function actualizarEntregaKit(id,entregado){
  const accion=entregado?'marcar como entregado':'registrar como no entregado';
  if(!confirm(`¿Confirmas ${accion} este pedido?`))return;
  try{
    await api(`/kits/solicitudes/${id}/entrega`,'PATCH',{entregado});
    await load();
    render();
  }catch(error){alert(`No se pudo actualizar la entrega: ${error.message}`)}
}
async function actualizarPagosPortal(){
  try{await load();render()}catch(error){alert('No se pudo actualizar el historial: '+error.message)}
}
function seleccionarDeportista(id){
  const actual=location.hash.slice(1).split('/')[0];
  const seccion=['cobros','sesiones','asistencia'].includes(actual)?actual:'rendimiento';
  location.hash=`#${seccion}/${encodeURIComponent(id)}`;
}
async function verComprobantePago(id){
  const ventana=window.open('','_blank');
  if(!ventana)return alert('Permite ventanas emergentes para ver el comprobante.');
  try{
    const response=await fetch(`/pagos/solicitudes/${id}/comprobante`,{headers:{Authorization:'Bearer '+tok()}});
    if(!response.ok)throw new Error('No se pudo abrir el comprobante (HTTP '+response.status+').');
    const archivo=URL.createObjectURL(await response.blob());
    ventana.location.href=archivo;
    setTimeout(()=>URL.revokeObjectURL(archivo),60000);
  }catch(error){
    ventana?.close();
    alert(error.message);
  }
}
async function aprobarSolicitudPago(id){
  if(!confirm('¿Aprobar esta solicitud? Se registrará un pago y se actualizará el saldo.'))return;
  const anteriores=S.solicitudes_pago;
  S.solicitudes_pago=anteriores.filter(item=>item.id!==id);
  render();
  try{
    const resultado=await api(`/pagos/solicitudes/${id}/aprobar`,'POST');
    await load();
    render();
    if(resultado.correo_notificado===false)alert('El pago quedó aprobado, pero no se enviaron las notificaciones por correo. Revisa la configuración SMTP y los registros del servidor.');
  }catch(error){
    S.solicitudes_pago=anteriores;
    render();
    alert('No se pudo aprobar: '+error.message);
  }
}
async function rechazarSolicitudPago(id){
  const observacion=prompt('Motivo del rechazo (se compartirá con quien envió el comprobante):');
  if(observacion===null)return;
  const anteriores=S.solicitudes_pago;
  S.solicitudes_pago=anteriores.filter(item=>item.id!==id);
  render();
  try{
    await api(`/pagos/solicitudes/${id}/rechazar`,'POST',{observacion});
    await load();
    render();
  }catch(error){
    S.solicitudes_pago=anteriores;
    render();
    alert('No se pudo rechazar: '+error.message);
  }
}
async function actualizarSolicitudesPago(){
  try{
    S.solicitudes_pago=await api('/pagos/solicitudes');
    render();
  }catch(error){
    if(error!==0)alert('No se pudieron actualizar las solicitudes de pago pendientes: '+error.message);
  }
}
function editarAlumno(id){
  const a=S.al.find(x=>x.id==id);
  const d=$('#d');
  d.innerHTML=`<form id="form-editar-alumno" enctype="multipart/form-data"><h3>Editar datos · ${esc(nom(a))}</h3>
    <div class="avatar-edit-preview">${avatar(a)}</div>
    <label>Documento (opcional)<input name="documento" value="${esc(a.documento||'')}" maxlength="20"></label>
    <label>Nombre completo<input name="nombre_completo" value="${esc(nom(a))}" maxlength="120" required></label>
    <label>Fecha de nacimiento<input name="fecha_nacimiento" type="date" value="${esc(a.fecha_nacimiento||'')}"></label>
    <label>Sexo<select name="sexo"><option value="">Sin especificar</option><option value="Masculino" ${a.sexo==='Masculino'?'selected':''}>Masculino</option><option value="Femenino" ${a.sexo==='Femenino'?'selected':''}>Femenino</option></select></label>
    <label>Nombre del acudiente<input name="nombre_acudiente" value="${esc(a.nombre_acudiente||'')}" maxlength="120"></label>
    <label>WhatsApp del acudiente<input name="telefono_acudiente" type="tel" value="${esc(a.telefono_acudiente||'')}" maxlength="20"></label>
    <label>Teléfono del deportista<input name="telefono" type="tel" value="${esc(a.telefono||'')}" maxlength="20"></label>
    <label class="file-field">Foto/avatar<input name="avatar" type="file" accept="image/jpeg,image/png,image/webp"></label>
    ${a.avatar_url?'<button class="btn sec" id="eliminar-avatar" type="button">Eliminar avatar actual</button>':''}
    <p class="sub">JPG, PNG o WEBP. Máximo 3 MB.</p>
    <div class="f"><button class="btn sec" value="x" formnovalidate>Cancelar</button><button class="btn" value="ok">Guardar</button></div>
  </form>`;
  d.showModal();
  const form=d.querySelector('#form-editar-alumno');
  const eliminar=d.querySelector('#eliminar-avatar');
  if(eliminar)eliminar.onclick=async()=>{
    if(!confirm('¿Eliminar el avatar de este deportista?'))return;
    try{w();await api('/alumnos/'+id+'/avatar','DELETE');await load();d.close();render()}
    catch(error){alert('No se pudo eliminar el avatar: '+error.message)}
  };
  form.onsubmit=async event=>{
    event.preventDefault();
    if(event.submitter.value!='ok')return d.close();
    const data=new FormData(form);
    const payload={
      documento:data.get('documento').trim()||null,
      nombre_completo:data.get('nombre_completo').trim(),
      sexo:data.get('sexo')||null,
      fecha_nacimiento:data.get('fecha_nacimiento')||null,
      nombre_acudiente:data.get('nombre_acudiente').trim()||null,
      telefono_acudiente:data.get('telefono_acudiente').trim()||null,
      telefono:data.get('telefono').trim()||null,
      categoria:a.categoria,
    };
    try{
      w();
      await api('/alumnos/'+id,'PUT',payload);
      const archivo=data.get('avatar');
      if(archivo instanceof File&&archivo.size){
        if(archivo.size>3*1024*1024)throw new Error('El avatar supera el límite de 3 MB.');
        const imagen=new FormData();
        imagen.append('archivo',archivo);
        const response=await fetch('/alumnos/'+id+'/avatar',{
          method:'POST',
          headers:tok()?{Authorization:'Bearer '+tok()}:{},
          body:imagen,
        });
        const body=await response.json().catch(()=>({}));
        if(!response.ok)throw new Error(body.detail||'No se pudo subir el avatar.');
      }
      await load();
      d.close();
      render();
    }catch(error){alert('No se pudieron guardar los datos: '+error.message)}
  };
}
async function estadoAlumno(id,v){try{w();await api('/alumnos/'+id+'/estado','PATCH',{activo:v});await load();render()}catch(x){alert('No se pudo cambiar el estado: '+x.message)}}
async function eliminarDeportista(id){
  const alumno=S.al.find(item=>item.id===id);
  if(!alumno)return;
  if(!confirm('¿Eliminar definitivamente esta ficha? No podrá eliminarse si tiene suscripciones, asistencias, evaluaciones, solicitudes de kits o accesos vinculados.'))return;
  const fichaAbierta=location.hash===`#alumno/${id}`;
  try{
    w();
    await api(`/alumnos/${id}`,'DELETE');
    await load();
    if(fichaAbierta)location.hash='#alumnos';
    else render();
  }catch(error){
    alert('No se pudo eliminar al deportista: '+error.message);
  }
}

/* ---- páginas ---- */
function panelSolicitudesPago(solicitudes){
  return`<section class="card"><div class="top payment-review-head"><div><h2>Transferencias pendientes (${solicitudes.length})</h2><p class="sub">Revisa el comprobante y aprueba o rechaza la solicitud.</p></div><button class="btn sec" onclick="actualizarSolicitudesPago()">Actualizar</button></div>
    ${solicitudes.length?solicitudes.map(item=>`<div class="r"><div><b>${g(item,'alumno')} · ${$$(item.monto)}</b><small>${g(item,'medio_pago')} · ${g(item,'plan')} · enviado por ${g(item,'usuario')} · ${g(item,'creado_en')}</small>${item.referencia?`<small>Referencia: ${g(item,'referencia')}</small>`:''}</div><div class="payment-review-actions"><button class="btn sec" onclick="verComprobantePago(${item.id})">Ver comprobante</button> <button class="btn" onclick="aprobarSolicitudPago(${item.id})">Aprobar</button> <button class="btn sec" onclick="rechazarSolicitudPago(${item.id})">Rechazar</button></div></div>`).join(''):'<p class="empty">No hay pagos pendientes de aprobación.</p>'}
  </section>`;
}
function estadoSesionPortal(alumno,sesion){
  const marca=asistenciaDeSesion(alumno.id,sesion);
  if(marca)return marca.presente===false?'ausente':'asistio';
  return new Date(sesion.fecha_hora)>=new Date()?'programada':'sin-registro';
}
function cambiarMesCalendario(incremento){
  mesPortal=new Date(mesPortal.getFullYear(),mesPortal.getMonth()+incremento,1);
  render();
}
function mesActualCalendario(){
  mesPortal=new Date();
  render();
}
function calendarioPortal(alumno){
  const anio=mesPortal.getFullYear(),mes=mesPortal.getMonth();
  const inicioMes=new Date(anio,mes,1);
  const finMes=new Date(anio,mes+1,0);
  const diasPrevios=(inicioMes.getDay()+6)%7;
  const inicioCalendario=new Date(anio,mes,1-diasPrevios);
  const tituloMes=new Intl.DateTimeFormat('es-CO',{month:'long',year:'numeric'}).format(inicioMes);
  const fechaLocal=fecha=>`${fecha.getFullYear()}-${String(fecha.getMonth()+1).padStart(2,'0')}-${String(fecha.getDate()).padStart(2,'0')}`;
  const horaSesion=fecha=>new Intl.DateTimeFormat('es-CO',{hour:'numeric',minute:'2-digit'}).format(new Date(fecha));
  const sesionesMes=S.sesiones.filter(sesion=>{
    const fecha=String(sesion.fecha_hora).slice(0,10);
    return sesion.categoria===alumno.categoria&&fecha>=fechaLocal(inicioMes)&&fecha<=fechaLocal(finMes);
  });
  const resumen={asistio:0,ausente:0,programada:0,sinRegistro:0};
  sesionesMes.forEach(sesion=>{
    const estado=estadoSesionPortal(alumno,sesion);
    if(estado==='asistio')resumen.asistio++;
    else if(estado==='ausente')resumen.ausente++;
    else if(estado==='programada')resumen.programada++;
    else resumen.sinRegistro++;
  });
  const dias=Array.from({length:42},(_,indice)=>{
    const fecha=new Date(inicioCalendario);
    fecha.setDate(inicioCalendario.getDate()+indice);
    const iso=fechaLocal(fecha);
    const sesionesDia=sesionesMes.filter(sesion=>String(sesion.fecha_hora).slice(0,10)===iso);
    return`<div class="calendar-day ${fecha.getMonth()!==mes?'calendar-day--outside':''}" aria-label="${iso}">
      <span class="calendar-day-number">${fecha.getDate()}</span>
      <div class="calendar-events">${sesionesDia.map(sesion=>{
        const estado=estadoSesionPortal(alumno,sesion);
        const texto={asistio:'Asistió',ausente:'No asistió',programada:'Programada','sin-registro':'Sin marcar'}[estado];
        return`<article class="calendar-event calendar-event--${estado}">
          <span class="calendar-event-time">${horaSesion(sesion.fecha_hora)}</span>
          <b>${g(sesion,'categoria')}</b>
          <span>${texto}</span>
          ${sesion.descripcion?`<small>${g(sesion,'descripcion')}</small>`:''}
        </article>`;
      }).join('')}</div>
    </div>`;
  }).join('');
  const encabezados=['Lun','Mar','Mié','Jue','Vie','Sáb','Dom'].map(dia=>`<span>${dia}</span>`).join('');
  const metricas=`<div class="calendar-summary">
    <div><b>${resumen.asistio}</b><span>Asistencias</span></div>
    <div><b>${resumen.ausente}</b><span>Ausencias registradas</span></div>
    <div><b>${resumen.programada}</b><span>Próximas sesiones</span></div>
    <div><b>${resumen.sinRegistro}</b><span>Sin marcar</span></div>
  </div>`;
  return`<section class="card calendar-card">
    <div class="calendar-toolbar"><div><p class="eyebrow">SESIONES Y ASISTENCIA</p><h2>${tituloMes}</h2></div>
      <div class="calendar-nav"><button class="btn sec" aria-label="Mes anterior" onclick="cambiarMesCalendario(-1)">‹</button><button class="btn sec" onclick="mesActualCalendario()">Hoy</button><button class="btn sec" aria-label="Mes siguiente" onclick="cambiarMesCalendario(1)">›</button></div>
    </div>
    ${metricas}
    <div class="calendar-legend"><span><i class="legend-dot legend-dot--present"></i>Asistió</span><span><i class="legend-dot legend-dot--absent"></i>No asistió</span><span><i class="legend-dot legend-dot--scheduled"></i>Programada</span><span><i class="legend-dot legend-dot--unmarked"></i>Sin marcar</span></div>
    <div class="training-calendar" aria-label="Sesiones de ${tituloMes}">
      <div class="calendar-weekdays">${encabezados}</div>
      <div class="calendar-days">${dias}</div>
    </div>
    ${sesionesMes.length?'':'<p class="empty">No hay sesiones programadas para esta categoría en este mes.</p>'}
    <p class="calendar-note">Las ausencias aparecen cuando el coach o la administración las registra. Una sesión sin marca no se cuenta como falta.</p>
  </section>`;
}
const fechaCalendarioSesion=fecha=>`${fecha.getFullYear()}-${String(fecha.getMonth()+1).padStart(2,'0')}-${String(fecha.getDate()).padStart(2,'0')}`;
const coloresSesiones=['#2563eb','#10b981','#f59e0b','#8b5cf6','#06b6d4','#f97316','#e11d48','#6366f1','#14b8a6','#84cc16'];
function cambiarMesSesiones(incremento){
  mesSesiones=new Date(mesSesiones.getFullYear(),mesSesiones.getMonth()+incremento,1);
  fechaSeleccionadaSesiones='';
  render();
}
function mesActualSesiones(){
  mesSesiones=new Date();
  fechaSeleccionadaSesiones=hoy();
  render();
}
function seleccionarDiaSesion(fecha){
  fechaSeleccionadaSesiones=fecha;
  const [anio,mes]=fecha.split('-').map(Number);
  mesSesiones=new Date(anio,mes-1,1);
  render();
}
function cambiarVistaSesiones(vista){
  vistaSesiones=vista;
  render();
}
function detalleSesionOrganizada(sesion){
  const categoria=g(sesion,'categoria');
  const indice=CATS.indexOf(categoria);
  const color=coloresSesiones[indice<0?0:indice%coloresSesiones.length];
  const fecha=new Date(sesion.fecha_hora);
  const finalizada=fecha<new Date();
  const hora=new Intl.DateTimeFormat('es-CO',{hour:'numeric',minute:'2-digit'}).format(fecha);
  const duracion=Number(sesion.duracion_minutos||60);
  return`<article class="session-agenda-item">
    <div class="session-agenda-time"><b>${hora}</b><span>${duracion} min</span></div>
    <div class="session-agenda-details">
      <div class="session-agenda-title"><i style="--session-color:${color}"></i><b>${categoria}</b><span class="p ${finalizada?'e':'ok'}">${finalizada?'Finalizada':'Programada'}</span></div>
      <p>Coach: ${g(sesion,'coach')||'Sin asignar'}</p>
      ${sesion.descripcion?`<small>${g(sesion,'descripcion')}</small>`:''}
    </div>
    <div class="schedule-actions"><button class="btn sec" onclick="editarSesion(${sesion.id})">Editar</button><button class="btn sec" onclick="eliminarSesion(${sesion.id})">Eliminar</button></div>
  </article>`;
}
function agruparSesionesCalendario(sesiones){
  const grupos=new Map();
  for(const sesion of sesiones){
    const clave=sesion.coach_id==null
      ?`sesion:${sesion.id}`
      :JSON.stringify([sesion.coach_id,new Date(sesion.fecha_hora).getTime(),Number(sesion.duracion_minutos||60)]);
    if(!grupos.has(clave))grupos.set(clave,[]);
    grupos.get(clave).push(sesion);
  }
  return[...grupos.values()];
}
function detalleBloqueSesiones(sesiones){
  if(sesiones.length===1)return detalleSesionOrganizada(sesiones[0]);
  const sesion=sesiones[0];
  const categorias=[...new Set(sesiones.map(item=>g(item,'categoria')))];
  const indice=CATS.indexOf(g(sesion,'categoria'));
  const color=coloresSesiones[indice<0?0:indice%coloresSesiones.length];
  const fecha=new Date(sesion.fecha_hora);
  const finalizada=fecha<new Date();
  const hora=new Intl.DateTimeFormat('es-CO',{hour:'numeric',minute:'2-digit'}).format(fecha);
  const duracion=Number(sesion.duracion_minutos||60);
  return`<article class="session-agenda-item session-agenda-item--group">
    <div class="session-agenda-time"><b>${hora}</b><span>${duracion} min</span></div>
    <div class="session-agenda-details">
      <div class="session-agenda-title"><i style="--session-color:${color}"></i><div class="session-agenda-categories">${categorias.map(categoria=>`<span>${categoria}</span>`).join('')}</div><span class="p ${finalizada?'e':'ok'}">${finalizada?'Finalizada':'Programada'}</span></div>
      <p>Coach: ${g(sesion,'coach')||'Sin asignar'}</p>
      <details class="session-agenda-group-manage">
        <summary>Ver sesiones y acciones (${sesiones.length})</summary>
        <div>${sesiones.map(item=>`<div class="session-agenda-group-row"><span>${g(item,'categoria')}${item.descripcion?` · ${g(item,'descripcion')}`:''}</span><div class="schedule-actions"><button class="btn sec" onclick="editarSesion(${item.id})">Editar</button><button class="btn sec" onclick="eliminarSesion(${item.id})">Eliminar</button></div></div>`).join('')}</div>
      </details>
    </div>
  </article>`;
}
function calendarioSesiones(listaSesiones){
  const anio=mesSesiones.getFullYear(),mes=mesSesiones.getMonth();
  const claveMes=`${anio}-${String(mes+1).padStart(2,'0')}`;
  const sesionesMes=listaSesiones.filter(sesion=>String(sesion.fecha_hora).slice(0,7)===claveMes);
  const bloquesMes=agruparSesionesCalendario(sesionesMes);
  if(!fechaSeleccionadaSesiones||!fechaSeleccionadaSesiones.startsWith(claveMes)){
    const proxima=sesionesMes.find(sesion=>new Date(sesion.fecha_hora)>=new Date());
    fechaSeleccionadaSesiones=String((proxima||sesionesMes.at(-1))?.fecha_hora||`${claveMes}-01`).slice(0,10);
  }
  const inicioMes=new Date(anio,mes,1);
  const inicioSemana=new Date(anio,mes,1-((inicioMes.getDay()+6)%7));
  const tituloMes=new Intl.DateTimeFormat('es-CO',{month:'long',year:'numeric'}).format(inicioMes);
  const diasSemana=['Lun','Mar','Mié','Jue','Vie','Sáb','Dom'].map(dia=>`<span>${dia}</span>`).join('');
  const dias=Array.from({length:42},(_,indice)=>{
    const fecha=new Date(inicioSemana);
    fecha.setDate(inicioSemana.getDate()+indice);
    const clave=fechaCalendarioSesion(fecha);
    const sesionesDia=agruparSesionesCalendario(listaSesiones.filter(sesion=>String(sesion.fecha_hora).slice(0,10)===clave));
    const accesible=sesionesDia.length
      ?`${clave}, ${sesionesDia.length} ${sesionesDia.length===1?'bloque':'bloques'}: ${sesionesDia.map(grupo=>`${String(grupo[0].fecha_hora).slice(11,16)} ${grupo.map(sesion=>g(sesion,'categoria')).join(', ')}`).join(', ')}`
      :clave;
    return`<button type="button" class="session-calendar-day ${fecha.getMonth()!==mes?'is-outside':''} ${clave===fechaSeleccionadaSesiones?'is-selected':''} ${clave===hoy()?'is-today':''} ${sesionesDia.length?'has-sessions':''}" aria-label="${accesible}" aria-pressed="${clave===fechaSeleccionadaSesiones}" onclick="seleccionarDiaSesion('${clave}')">
      <span class="session-calendar-day-heading"><b>${fecha.getDate()}</b>${sesionesDia.length?`<span class="session-calendar-count">${sesionesDia.length}</span>`:''}</span>
      <span class="session-calendar-dots">${sesionesDia.slice(0,3).map(grupo=>{
        const sesion=grupo[0];
        const indice=CATS.indexOf(g(sesion,'categoria'));
        const color=coloresSesiones[indice<0?0:indice%coloresSesiones.length];
        return`<i style="--session-color:${color}" title="${grupo.map(item=>g(item,'categoria')).join(', ')}"></i>`;
      }).join('')}</span>
    </button>`;
  }).join('');
  const sesionesSeleccionadas=agruparSesionesCalendario(listaSesiones.filter(sesion=>String(sesion.fecha_hora).slice(0,10)===fechaSeleccionadaSesiones));
  const tituloDia=new Intl.DateTimeFormat('es-CO',{weekday:'long',day:'numeric',month:'long',year:'numeric'}).format(new Date(`${fechaSeleccionadaSesiones}T12:00:00`));
  const agenda=sesionesSeleccionadas.length
    ?sesionesSeleccionadas.map(detalleBloqueSesiones).join('')
    :'<p class="empty session-agenda-empty">No hay sesiones en esta fecha. Elige otro día del calendario.</p>';
  return`<div class="sessions-calendar-layout">
    <section class="sessions-calendar-board">
      <div class="sessions-calendar-toolbar"><div><p class="eyebrow">CALENDARIO DE ENTRENAMIENTOS</p><h2>${tituloMes}</h2><span>${bloquesMes.length} ${bloquesMes.length===1?'bloque este mes':'bloques este mes'}</span></div>
        <div class="calendar-nav"><button class="btn sec" aria-label="Mes anterior" onclick="cambiarMesSesiones(-1)">‹</button><button class="btn sec" onclick="mesActualSesiones()">Hoy</button><button class="btn sec" aria-label="Mes siguiente" onclick="cambiarMesSesiones(1)">›</button></div>
      </div>
      <div class="session-calendar-grid"><div class="session-calendar-weekdays">${diasSemana}</div><div class="session-calendar-days">${dias}</div></div>
      <p class="sessions-calendar-legend"><i></i> Día con entrenamiento <span>Selecciona un día para ver la agenda</span></p>
    </section>
    <section class="session-agenda"><div class="session-agenda-heading"><div><p class="eyebrow">AGENDA DEL DÍA</p><h2>${tituloDia}</h2></div><span class="dashboard-count">${sesionesSeleccionadas.length}</span></div>${agenda}</section>
  </div>`;
}
function listaSesionesOrganizada(listaSesiones){
  if(!listaSesiones.length)return'<p class="empty">Todavía no hay sesiones programadas.</p>';
  const grupos=new Map();
  for(const sesion of listaSesiones){
    const fecha=String(sesion.fecha_hora).slice(0,10);
    if(!grupos.has(fecha))grupos.set(fecha,[]);
    grupos.get(fecha).push(sesion);
  }
  return`<div class="sessions-list">${[...grupos].map(([fecha,sesionesDia])=>`<section class="sessions-list-day">
    <div class="sessions-list-date"><div><p class="eyebrow">${sesionesDia.length} ${sesionesDia.length===1?'SESIÓN':'SESIONES'}</p><h3>${new Intl.DateTimeFormat('es-CO',{weekday:'long',day:'numeric',month:'long',year:'numeric'}).format(new Date(`${fecha}T12:00:00`))}</h3></div></div>
    <div class="sessions-list-items">${sesionesDia.map(detalleSesionOrganizada).join('')}</div>
  </section>`).join('')}</div>`;
}
const P={
inicio(){
  const fecha=new Intl.DateTimeFormat('es-CO',{weekday:'long',day:'numeric',month:'long'}).format(new Date());
  if(S.me.rol==='entrenador'){
    const hoyAs=S.as.filter(a=>String(a.fecha)===hoy());
    const ahora=new Date();
    const sesionesProximas=S.sesiones.filter(sesion=>
      Number(sesion.coach_id)===Number(S.me.id)&&new Date(sesion.fecha_hora)>=ahora
    ).sort((a,b)=>new Date(a.fecha_hora)-new Date(b.fecha_hora));
    const agendaSesiones=sesionesProximas.length
      ?listaSesionesOrganizada(sesionesProximas.slice(0,5))
      :'<p class="empty">No tienes sesiones programadas próximamente. Puedes crear la siguiente desde aquí.</p>';
    return`<div class="dashboard-layout dashboard-coach-layout"><section class="dashboard-hero"><div><p class="eyebrow">Hola, equipo FVC · ${fecha}</p><h1>Tu equipo</h1></div><div class="hero-icon">${icon('chart',30)}</div></section>
    <div class="metrics-grid"><div class="metric-card"><span class="metric-icon">${icon('users')}</span><div><span>Deportistas</span><b>${S.al.filter(act).length}</b></div></div><div class="metric-card"><span class="metric-icon">${icon('check')}</span><div><span>Asistencias hoy</span><b>${hoyAs.length}</b></div></div><div class="metric-card"><span class="metric-icon">${icon('calendar')}</span><div><span>Sesiones próximas</span><b>${sesionesProximas.length}</b></div></div></div>
    <div class="quick-actions"><a class="quick-action" href="#alumnos">${icon('users')}<span>Ver deportistas</span></a><a class="quick-action" href="#asistencia">${icon('check')}<span>Tomar asistencia</span></a><a class="quick-action" href="#horas">${icon('calendar')}<span>Registrar horas</span></a></div>
    <section class="card coach-upcoming-sessions"><div class="section-heading"><div><p class="eyebrow">AGENDA</p><h2>Próximas sesiones <span class="dashboard-count">${sesionesProximas.length}</span></h2></div><button class="btn" onclick="nuevaSesion()">+ Programar sesiones</button></div>${agendaSesiones}${sesionesProximas.length>5?'<p class="sub"><a href="#sesiones">Ver todas las sesiones</a></p>':''}</section>
    ${rendBase()}</div>`;
  }
  const administrador=S.me.rol==='administrador';
  const m=hoy().slice(0,7),ing=S.pa.filter(p=>mes(p)==m).reduce((s,p)=>s+monto(p),0),pc=porCobrar();
  const recordatorios=S.su.filter(s=>{
    const restantes=dias(String(s.fecha_fin));
    return Number(s.saldo_pendiente)>0&&restantes>=0&&restantes<=5;
  }).sort((a,b)=>String(a.fecha_fin).localeCompare(String(b.fecha_fin)));
  const activos=S.al.filter(act).length;
  const asistencia=pctAs(S.as);
  const categorias=cats().map(nombre=>({
    nombre,
    cantidad:S.al.filter(a=>act(a)&&g(a,'categoria')===nombre).length,
  }));
  const totalCategorias=categorias.reduce((total,categoria)=>total+categoria.cantidad,0);
  const coloresCategorias=['#2563eb','#10b981','#f59e0b','#8b5cf6','#06b6d4','#f97316','#e11d48','#6366f1','#14b8a6','#84cc16'];
  let avanceCategorias=0;
  const segmentosCategorias=totalCategorias
    ?categorias.map((categoria,indice)=>{
      const inicio=avanceCategorias;
      avanceCategorias+=categoria.cantidad/totalCategorias*100;
      return`${coloresCategorias[indice%coloresCategorias.length]} ${inicio}% ${avanceCategorias}%`;
    }).join(',')
    :'var(--l) 0 100%';
  const alertasVencimiento=`<div class="dashboard-reminders"><div class="dashboard-reminders-heading"><span><i>${icon('calendar',14)}</i> Próximos pagos</span><b class="dashboard-count">${recordatorios.length}</b><a href="#pagos">Ver todos</a></div>${recordatorios.length?`<div class="dashboard-reminder-list">${recordatorios.slice(0,8).map(item=>{const restantes=dias(String(item.fecha_fin)),alumno=S.al.find(a=>a.id===item.alumno_id);return`<div class="dashboard-reminder-row"><span class="reminder-icon">${icon('calendar',15)}</span><div><b>${alumno?nom(alumno):'Deportista'}</b><small>${restantes===0?'Hoy':`${restantes} días`}</small></div><b>${$$(item.saldo_pendiente)}</b></div>`}).join('')}</div>`:'<p class="dashboard-reminders-empty">No hay pagos por vencer en los próximos 5 días.</p>'}</div>`;
  return`<div class="dashboard-layout"><section class="dashboard-hero"><div><p class="eyebrow">Hola, equipo FVC · ${fecha}</p><h1>Resumen de la escuela</h1></div><div class="hero-icon">${icon('chart',30)}</div></section>
  <div class="metrics-grid"><div class="metric-card featured"><span class="metric-icon">${icon('wallet')}</span><div><span>Ingresos del mes</span><b>${$$(ing)}</b></div></div><div class="metric-card"><span class="metric-icon">${icon('users')}</span><div><span>Deportistas activos</span><b>${activos}</b></div></div><div class="metric-card"><span class="metric-icon">${icon('tag')}</span><div><span>Por cobrar</span><b>${pc.length}</b></div></div><div class="metric-card metric-attendance"><span class="metric-icon">${icon('check')}</span><div><span>Asistencia</span><b>${asistencia}%</b></div><span class="metric-donut" style="--progress:${asistencia}%" role="img" aria-label="Asistencia: ${asistencia}%"><span>${asistencia}%</span></span></div></div>
  <section class="quick-actions"><a class="quick-action" href="#alumnos" onclick="setTimeout(nuevoAlumno,50)">${icon('users')}<span>Nuevo deportista</span></a>${administrador?`<button class="quick-action" onclick="elegirAlumno()">${icon('wallet')}<span>Registrar pago</span></button>`:''}<a class="quick-action" href="#asistencia">${icon('check')}<span>Tomar asistencia</span></a></section>
  <div class="dashboard-columns"><section class="card dashboard-debts"><div class="section-heading"><div><p class="eyebrow">PAGOS</p><h2>Por cobrar <span class="dashboard-count">${pc.length}</span></h2></div><a href="#pagos">Ver todos</a></div>${pc.length?pc.slice(0,5).map(x=>`<div class="r dashboard-debt-row"><div><b>${nom(x.a)}</b><small>${g(x.a,'categoria')}</small></div><span class="p ${x.e[1]}">${x.e[0]}</span></div>`).join(''):'<p class="empty">Todo al día.</p>'}${alertasVencimiento}</section><div class="dashboard-visual-column"><section class="card dashboard-category"><div class="section-heading"><div><p class="eyebrow">PLANTEL</p><h2>Por categoría</h2></div><span class="dashboard-count">${activos}</span></div><div class="category-overview"><div class="category-donut" style="--category-segments:${segmentosCategorias}" role="img" aria-label="Distribución de ${totalCategorias} deportistas por categoría"><div><b>${totalCategorias}</b><span>activos</span></div></div><div class="category-legend">${categorias.map((categoria,indice)=>`<div class="category-legend-item ${categoria.cantidad?'':'is-empty'}"><i style="--category-color:${coloresCategorias[indice%coloresCategorias.length]}"></i><span>${categoria.nombre}</span><b>${categoria.cantidad}</b></div>`).join('')}</div></div></section>${graficoIngresosDashboard()}${graficoAsistenciaDashboard()}${rendBase()}</div></div></div>`;
},
alumnos(){
  const puedeGestionar=['administrador','colaborador'].includes(S.me.rol);
  const administrador=S.me.rol==='administrador';
  const acciones=puedeGestionar?`<div class="student-actions"><button class="btn" onclick="nuevoAlumno()">+ Nuevo deportista</button><button class="btn sec" onclick="importarDeportistas()">Importar desde Excel</button>${administrador?'<button class="btn sec" onclick="gestionarRestriccionesAcceso()">Restricciones por documento</button>':''}</div>`:'';
  const filtro=filtros.alumnos;
  const lista=S.al.filter(a=>
    coincide(filtro.texto,nom(a),a.documento,a.telefono,a.telefono_acudiente)
    &&(!filtro.categoria||a.categoria===filtro.categoria)
    &&(!filtro.estado||(filtro.estado==='activo'?act(a):!act(a)))
  );
  return`<div class="top"><div><h1>Deportistas</h1><p class="sub">${S.al.length} registrados</p></div>${acciones}</div>
  <div class="filter-grid">
    <label>Buscar<input id="filtro-alumnos-texto" type="search" placeholder="Nombre, documento o teléfono" value="${esc(filtro.texto)}" oninput="cambiarFiltro('alumnos','texto',this.value)"></label>
    <label>Categoría<select onchange="cambiarFiltro('alumnos','categoria',this.value)">${opcionesFiltro([['','Todas'],...cats().map(c=>[c,c])],filtro.categoria)}</select></label>
    <label>Estado<select onchange="cambiarFiltro('alumnos','estado',this.value)">${opcionesFiltro([['','Todos'],['activo','Activos'],['inactivo','Inactivos']],filtro.estado)}</select></label>
    <button class="btn sec clear-filter" onclick="limpiarFiltros('alumnos')">Limpiar filtros</button>
  </div>
  <div class="card"><p class="sub">${lista.length} de ${S.al.length} deportistas</p>${lista.length?lista.map(a=>{const e=est(a),pendientes=datosPendientesAlumno(a);return`<div class="r athlete-row">${avatar(a)}<a href="#alumno/${a.id}" style="color:inherit;text-decoration:none"><b>${nom(a)}</b><small>${g(a,'categoria')} · ${g(a,'telefono_acudiente','telefono')||'sin teléfono'}${act(a)?'':' · Inactivo'}</small></a><div class="athlete-actions">${pendientes.length?`<span class="p w" title="${esc('Datos pendientes: '+pendientes.join(', '))}" aria-label="${esc('Datos pendientes: '+pendientes.join(', '))}">⚠ Incompleta</span>`:''}<span class="p ${e[1]}">${e[0]}</span>${puedeGestionar?`<button class="btn sec" aria-label="Eliminar deportista" title="Eliminar deportista" onclick="eliminarDeportista(${a.id})">${icon('trash',15)}<span>Eliminar</span></button>`:''}${administrador&&puedeCobrarAlumno(a.id)?`<button class="btn sec" onclick="cobrar(${a.id})">Cobrar</button>`:''}</div></div>`}).join(''):S.al.length?'<p class="empty">No hay deportistas que coincidan con los filtros.</p>':S.me.rol==='entrenador'?'<p class="empty">No hay deportistas activos para mostrar.</p>':'<p class="empty">Aún no hay deportistas. Agrega el primero o impórtalos desde Excel.</p>'}</div>`;
},
portal(deportistaId,seccion='rendimiento'){
  const acudiente=S.me.rol==='acudiente';
  if(!S.al.length)return`<section class="performance-hero"><p class="eyebrow">PERFIL DEPORTIVO</p><h1>${acudiente?'Aún no hay deportistas vinculados':'Tu perfil deportivo'}</h1><p>Contacta a la administración para vincular una ficha a este acceso.</p></section>`;
  const a=S.al.find(item=>item.id===Number(deportistaId))||S.al[0];
  const asistencias=S.as.filter(item=>item.alumno_id===a.id).sort((x,y)=>String(y.fecha).localeCompare(String(x.fecha)));
  const evaluaciones=evs(a.id);
  const obligaciones=S.obligaciones.filter(item=>item.alumno_id===a.id);
  const solicitudes=S.mis_solicitudes_pago.filter(item=>item.alumno_id===a.id);
  const pagos=S.mis_pagos.filter(item=>item.alumno_id===a.id);
  const comprasKit=S.mis_kits.filter(item=>item.alumno_id===a.id&&item.categoria_producto==='Kit');
  const ultimaCompraKit=[...comprasKit].sort((x,y)=>String(y.creado_en).localeCompare(String(x.creado_en)))[0];
  const uniformeCompleto=ultimaCompraKit?.estado==='Aprobada'&&ultimaCompraKit.entregado;
  const compraAprobadaPendienteEntrega=ultimaCompraKit?.estado==='Aprobada'&&!ultimaCompraKit.entregado;
  const compraEnRevision=ultimaCompraKit?.estado==='Pendiente';
  const kitsComprables=S.kits.some(item=>item.activo&&Number(item.precio)>0);
  const estadoUniforme=uniformeCompleto
    ?['Uniforme entregado','ok','La entrega del uniforme fue confirmada']
    :compraAprobadaPendienteEntrega
      ?['Pago aprobado · pendiente entrega','w','El pago está aprobado; falta confirmar la entrega']
      :compraEnRevision
        ?['Compra en revisión','w','El soporte está pendiente de aprobación']
        :['Pendiente de compra','e',ultimaCompraKit?.estado==='Rechazada'
        ?`Última solicitud rechazada${ultimaCompraKit.observacion_admin?': '+g(ultimaCompraKit,'observacion_admin'):''}`
        :'Aún no hay una compra aprobada'];
  const saldoTotal=obligaciones.reduce((total,item)=>total+(Number(item.saldo_pendiente)||0),0);
  const selector=acudiente&&S.al.length>1?`<label class="athlete-picker">Seleccionar deportista<select aria-label="Seleccionar deportista" onchange="seleccionarDeportista(this.value)">${S.al.map(item=>`<option value="${item.id}" ${item.id===a.id?'selected':''}>${nom(item)}</option>`).join('')}</select></label>`:'';
  const siguiente=proximaSesion(a.categoria);
  const tarjetaSesion=`<section class="card next-session"><div><p class="eyebrow">PRÓXIMA SESIÓN</p><h2>${siguiente?fechaSesion(siguiente.fecha_hora):'Sin sesión programada'}</h2><p>${siguiente?`${g(siguiente,'categoria')}${siguiente.descripcion?' · '+g(siguiente,'descripcion'):''}`:'Aún no hay una próxima sesión para esta categoría.'}</p></div>${icon('calendar',24)}</section>`;
  const titulo={
    cobros:'Cobros y pagos',
    sesiones:'Sesiones y asistencia',
  }[seccion]||(acudiente?'Rendimiento deportivo':'Mi rendimiento');
  const descripcion={
    cobros:'Consulta tus saldos, pagos y comprobantes.',
    sesiones:'Consulta en un solo calendario los entrenamientos y la asistencia registrada en cada sesión.',
  }[seccion]||(acudiente?'Consulta el progreso de cada deportista vinculado.':'Resumen de tu progreso, asistencia y evaluaciones.');
  if(seccion==='sesiones'){
    return`<div class="portal-heading"><div><p class="eyebrow">${acudiente?'PANEL FAMILIAR':'MI ESPACIO DEPORTIVO'}</p><h1>${titulo}</h1><p class="sub">${descripcion}</p></div>${selector}</div>
      <section class="performance-hero"><div class="performance-profile">${avatar(a)}<div><p class="eyebrow">CALENDARIO DE ENTRENAMIENTOS Y ASISTENCIA</p><h2>${nom(a)}</h2><p>${g(a,'categoria')} · Ingreso al club: ${fechaCorta(g(a,'fecha_ingreso'))}</p></div></div><span class="performance-tag">${icon('calendar')} Sesiones y asistencia</span></section>
      ${calendarioPortal(a)}`;
  }
  const detalleAsistencias=asistenciasExpandido.has(a.id)
    ?`<section class="card attendance-history" id="asistencia-detalle-${a.id}"><div class="section-heading"><div><p class="eyebrow">HISTORIAL COMPLETO</p><h2>Asistencias y faltas</h2></div></div>${asistencias.length?asistencias.map(item=>`<div class="r"><span>${fechaCorta(g(item,'fecha'))}</span><span class="p ${item.presente===false?'e':'ok'}">${item.presente===false?'No asistió':'Asistió'}</span></div>`).join(''):'<p class="empty">Aún no hay asistencias registradas.</p>'}</section>`
    :'';
  const uniforme=`<section class="card uniform-status"><div><p class="eyebrow">UNIFORME DEPORTIVO</p><h2>${estadoUniforme[0]}</h2><p class="sub">${estadoUniforme[2]}</p>${ultimaCompraKit?`<small>Última solicitud: ${g(ultimaCompraKit,'tipo_kit')} · ${fechaCorta(String(ultimaCompraKit.creado_en).slice(0,10))}</small>`:''}</div><div><span class="p ${estadoUniforme[1]}">${estadoUniforme[0]}</span>${kitsComprables?` <button class="btn sec" onclick="solicitarKit(${a.id})">${uniformeCompleto?'Comprar otro kit o accesorio':'Comprar kit o accesorio'}</button>`:''}</div></section>`;
  const rendimiento=`${tarjetaSesion}${panelRendimiento(asistencias,evaluaciones,a.id)}${detalleAsistencias}`;
  const cobros=`<div class="portal-columns ${pagos.length?'':'single'}"><section class="card"><div class="section-heading"><div><p class="eyebrow">ESTADO DE CUENTA</p><h2>Planes y pagos pendientes</h2></div></div>${obligaciones.length?`<p class="sub">Saldo pendiente: <b>${$$(saldoTotal)}</b></p>${obligaciones.map(item=>`<div class="r"><div><b>${g(item,'plan')}</b><small>${g(item,'estado_pago')} · vence ${g(item,'fecha_fin')}${Number(item.recargo_extemporaneo)>0?' · incluye recargo de '+$$(item.recargo_extemporaneo):''}</small></div><div><b>${$$(item.saldo_pendiente)}</b> <button class="btn sec" onclick="pagarObligacion(${item.suscripcion_id},'NEQUI')">NEQUI</button> <button class="btn sec" onclick="pagarObligacion(${item.suscripcion_id},'DAVIPLATA')">DAVIPLATA</button></div></div>`).join('')}`:'<p class="empty">No hay saldos pendientes.</p>'}</section>
    ${pagos.length?`<section class="card"><h2>Pagos confirmados</h2>${pagos.map(item=>`<div class="r"><div><b>${$$(item.monto)}</b><small>${g(item,'metodo_pago')} · ${g(item,'fecha_pago')} · ${g(item,'referencia')}</small></div><button class="btn sec" onclick="verReciboPortal(${item.id})">Ver recibo</button></div>`).join('')}</section>`:''}</div>
    ${solicitudes.length?`<section class="card"><div class="top" style="margin:0"><h2>Comprobantes enviados</h2><button class="btn sec" onclick="actualizarPagosPortal()">Actualizar</button></div>${solicitudes.map(item=>`<div class="r"><div><b>${g(item,'plan')} · ${g(item,'medio_pago')} · ${$$(item.monto)}</b><small>${g(item,'creado_en')} · ${g(item,'estado')}${item.revisado_en?` · Revisado ${fechaCorta(String(item.revisado_en).slice(0,10))}`:''}</small>${item.observacion_admin?`<small>Motivo: ${g(item,'observacion_admin')}</small>`:''}</div><div><span class="p ${item.estado==='Aprobada'?'ok':item.estado==='Rechazada'?'e':'w'}">${item.estado==='Aprobada'?'Pago aprobado':g(item,'estado')}</span>${item.tiene_comprobante?` <button class="btn sec" onclick="verComprobantePropio(${item.id})">Ver comprobante</button>`:''}</div></div>`).join('')}</section>`:''}`;
  return`<div class="portal-heading"><div><p class="eyebrow">${acudiente?'PANEL FAMILIAR':'MI ESPACIO DEPORTIVO'}</p><h1>${titulo}</h1><p class="sub">${descripcion}</p></div>${selector}</div>
    <section class="performance-hero"><div class="performance-profile">${avatar(a)}<div><p class="eyebrow">PERFIL DEPORTIVO</p><h2>${nom(a)}</h2><p>${g(a,'categoria')} · Documento ${g(a,'documento')}</p><p>Ingreso al club: ${fechaCorta(g(a,'fecha_ingreso'))}</p></div></div><span class="performance-tag">${icon(seccion==='cobros'?'wallet':'chart')} ${seccion==='cobros'?'Estado de cuenta':'Seguimiento deportivo'}</span></section>
    ${uniforme}
    ${seccion==='cobros'?cobros:rendimiento}`;
},
kits(){
  const administrador=S.me.rol==='administrador';
  const kitTabs=administrador
    ?[['catalogo','Catálogo'],['solicitudes','Compras pendientes'],['seguimiento','Seguimiento']]
    :[['catalogo','Catálogo'],['mis-compras','Mis compras']];
  const pestanas=pestanasModulo('kits',kitTabs);
  if(administrador){
    const pendientes=S.solicitudes_kit||[];
    const seguimiento=S.seguimiento_kit||[];
    const contenido=vistaApp.pestañas.kits==='solicitudes'
      ?`<div class="card"><h2>Compras pendientes (${pendientes.length})</h2>${pendientes.length?pendientes.map(item=>`<div class="r"><div><b>${g(item,'alumno')} · ${g(item,'tipo_kit')}</b><small>Solicitó: ${g(item,'solicitante')} (${g(item,'rol_solicitante')}) · ${$$(item.monto)} · ${g(item,'categoria_producto')||'Kit'} · Talla ${g(item,'talla')||'sin especificar'} · ${g(item,'medio_pago')} · ${g(item,'creado_en')}</small>${item.referencia?`<small>Referencia: ${g(item,'referencia')}</small>`:''}</div><div><button class="btn sec" onclick="abrirArchivoProtegido('/kits/solicitudes/${item.id}/comprobante')">Ver soporte</button> <button class="btn" onclick="revisarSolicitudKit(${item.id},true)">Aprobar</button> <button class="btn sec" onclick="revisarSolicitudKit(${item.id},false)">Rechazar</button></div></div>`).join(''):'<p class="empty">No hay compras pendientes de revisión.</p>'}</div>`
      :vistaApp.pestañas.kits==='seguimiento'
        ?`<div class="card"><h2>Kits aprobados · seguimiento de entrega (${seguimiento.length})</h2><p class="sub">Aquí aparecen los pedidos con el pago aprobado. Marca si ya fueron entregados.</p>${seguimiento.length?seguimiento.map(item=>`<div class="r"><div><b>${g(item,'alumno')} · ${g(item,'tipo_kit')}</b><small>Solicitó: ${g(item,'solicitante')} (${g(item,'rol_solicitante')}) · ${g(item,'categoria_producto')||'Kit'} · Talla ${g(item,'talla')||'sin especificar'}</small><small>${$$(item.monto)} · ${g(item,'medio_pago')} · Pedido: ${g(item,'creado_en')}</small>${item.entregado?`<small>Entregado ${item.fecha_entrega?`el ${fechaCorta(String(item.fecha_entrega).slice(0,10))}`:''}${item.entregado_por?` por ${g(item,'entregado_por')}`:''}</small>`:''}</div><div><span class="p ok">Pago aprobado</span> <span class="p ${item.entregado?'ok':'w'}">Entrega: ${item.entregado?'Entregado':'Pendiente'}</span><div class="kit-admin-actions"><button class="btn sec" onclick="actualizarEntregaKit(${item.id},${!item.entregado})">${item.entregado?'Revertir entrega':'Marcar entregado'}</button></div></div></div>`).join(''):'<p class="empty">No hay kits con pago aprobado pendientes de seguimiento.</p>'}</div>`
        :`<div class="card"><div class="section-heading"><div><h2>Catálogo de productos</h2><p class="sub">Kits deportivos y accesorios disponibles en la escuela.</p></div><button class="btn" onclick="nuevoProductoKit()">+ Agregar producto</button></div>${(S.kits||[]).length?(S.kits||[]).map(kit=>`<div class="kit-admin-row">${imagenProductoKit(kit)}<div class="kit-admin-details"><b>${g(kit,'nombre')} <span class="p ${kit.activo?'ok':'e'}">${g(kit,'categoria_producto')||'Kit'} · ${kit.activo?'Disponible':'No disponible'}</span></b><small>${Number(kit.precio)>0?$$(kit.precio):'Precio sin configurar'}</small>${kit.contenido?`<small>${g(kit,'contenido')}</small>`:'<small>Sin descripción</small>'}<div class="kit-admin-actions"><button class="btn sec" onclick="editarProductoKit(${kit.id})">Editar</button><button class="btn sec" onclick="subirImagenProducto(${kit.id})">${kit.tiene_imagen?'Cambiar imagen':'Agregar imagen'}</button>${kit.tiene_imagen?`<button class="btn sec" onclick="eliminarImagenProducto(${kit.id})">Quitar imagen</button>`:''}<button class="btn danger" onclick="eliminarProductoKit(${kit.id})">Eliminar</button></div></div></div>`).join(''):'<p class="empty">Agrega el primer kit o accesorio al catálogo.</p>'}</div>`;
    return`<div class="top"><div><h1>Kits y accesorios</h1><p class="sub">Gestiona el catálogo y valida los pagos de compras.</p></div></div>${pestanas}${contenido}`;
  }
  const disponibles=(S.kits||[]).filter(kit=>kit.activo);
  const contenido=vistaApp.pestañas.kits==='mis-compras'
    ?`<div class="card"><h2>Mis compras</h2>${(S.mis_kits||[]).length?S.mis_kits.map(item=>`<div class="r"><div><b>${g(item,'tipo_kit')} · ${$$(item.monto)}</b><small>${g(item,'alumno')} · ${g(item,'categoria_producto')||'Kit'} · Talla ${g(item,'talla')||'sin especificar'} · ${g(item,'medio_pago')} · ${g(item,'creado_en')}</small><small>Solicitó: ${g(item,'solicitante')} (${g(item,'rol_solicitante')})</small>${item.entregado?`<small>Entrega confirmada${item.fecha_entrega?` el ${fechaCorta(String(item.fecha_entrega).slice(0,10))}`:''}${item.entregado_por?` por ${g(item,'entregado_por')}`:''}</small>`:''}${item.observacion_admin?`<small>Motivo: ${g(item,'observacion_admin')}</small>`:''}</div><div><span class="p ${item.estado==='Aprobada'?'ok':item.estado==='Rechazada'?'e':'w'}">Pago: ${g(item,'estado')}</span><br><span class="p ${item.entregado?'ok':item.estado==='Aprobada'?'w':'e'}">Entrega: ${item.entregado?'Entregado':item.estado==='Aprobada'?'Pendiente':'No habilitada'}</span></div></div>`).join(''):'<p class="empty">Aún no tienes compras solicitadas.</p>'}</div>`
    :`<div class="card"><div class="section-heading"><div><h2>Catálogo</h2><p class="sub">Elige un producto para consultar su precio y comprar.</p></div><button class="btn" onclick="solicitarKit()">Comprar producto</button></div>${disponibles.length?disponibles.map(kit=>`<div class="kit-catalog-item">${imagenProductoKit(kit)}<div class="r"><div><b>${g(kit,'nombre')}</b><small>${g(kit,'categoria_producto')||'Kit'} · ${Number(kit.precio)>0?$$(kit.precio):'Precio aún no configurado'}</small></div></div>${contenidoVisibleKit(kit)}</div>`).join(''):'<p class="empty">No hay productos disponibles por el momento.</p>'}</div>`;
  return`<div class="top"><div><h1>Kits y accesorios</h1><p class="sub">Compra productos de la escuela y adjunta tu soporte de pago.</p></div></div>${pestanas}${contenido}`;
},
sesiones(){
  const listaSesiones=[...S.sesiones].sort((a,b)=>new Date(a.fecha_hora)-new Date(b.fecha_hora));
  return`<div class="top"><div><h1>Sesiones de clase</h1><p class="sub">Programa entrenamientos por categoría, fecha, hora, duración y coach encargado.</p></div><button class="btn" onclick="nuevaSesion()">+ Programar sesión</button></div>
    <section class="card sessions-panel">
      <div class="sessions-panel-heading"><div><p class="eyebrow">PLANIFICACIÓN</p><h2>Calendario y agenda</h2></div><div class="schedule-view-toggle" role="group" aria-label="Vista de sesiones"><button type="button" aria-pressed="${vistaSesiones==='calendario'}" onclick="cambiarVistaSesiones('calendario')">${icon('calendar',16)} Calendario</button><button type="button" aria-pressed="${vistaSesiones==='lista'}" onclick="cambiarVistaSesiones('lista')">${icon('check',16)} Listado</button></div></div>
      ${vistaSesiones==='calendario'?calendarioSesiones(listaSesiones):listaSesionesOrganizada(listaSesiones)}
    </section>`;
},
cuenta(){
  return`<section class="account-hero"><div class="account-avatar">${icon('user',26)}</div><div><p class="eyebrow">PERFIL PERSONAL</p><h1>Mi cuenta</h1><p>${rolNombre(S.me.rol)}</p></div></section>
    <div class="account-grid"><section class="card"><div class="section-heading"><div><p class="eyebrow">INFORMACIÓN</p><h2>Datos de acceso</h2></div></div><form class="account-form" onsubmit="guardarMiCuenta(event)"><label>Nombre de usuario<input name="username" value="${g(S.me,'username')}" autocomplete="username" required minlength="3" maxlength="50"></label><label>Correo electrónico<input name="email" type="email" value="${g(S.me,'email')}" autocomplete="email" required maxlength="100"></label><p class="form-message" data-error role="alert"></p><button class="btn" type="submit">Guardar cambios</button></form></section>
    <section class="card"><div class="section-heading"><div><p class="eyebrow">SEGURIDAD</p><h2>Contraseña</h2></div>${icon('lock')}</div><p class="account-description">Actualiza tu contraseña cuando lo necesites. No hace falta ingresar la contraseña actual.</p><button class="btn sec" onclick="cambiarMiContrasena()">Cambiar contraseña</button></section>
    <section class="card account-logout"><div><p class="eyebrow">SESIÓN</p><h2>Cerrar sesión</h2><p class="account-description">Termina el acceso a tu cuenta en este dispositivo.</p></div><button class="btn danger" onclick="salir()">${icon('logout')}Salir de mi cuenta</button></section></div>`;
},
accesos(){
  const filtro=filtros.accesos;
  const pestaña=vistaApp.pestañas.accesos;
  const lista=S.usuarios.filter(usuario=>{
    const vinculados=(usuario.alumno_ids||[]).map(id=>S.al.find(a=>a.id===id)).filter(Boolean);
    return coincide(filtro.texto,usuario.username,usuario.email,...vinculados.flatMap(a=>[nom(a),a.documento]))
      &&(pestaña==='todos'||usuario.rol===pestaña)
      &&(!filtro.rol||usuario.rol===filtro.rol)
      &&(!filtro.estado||(filtro.estado==='activo'?usuario.activo:!usuario.activo));
  });
  const roles=[['','Todos'],...Object.entries({administrador:'Administrador',entrenador:'Coach',colaborador:'Colaborador',alumno:'Deportista',acudiente:'Acudiente'})];
  return`<div class="top"><div><h1>Accesos</h1><p class="sub">Cuentas y fichas vinculadas</p></div><button class="btn" onclick="nuevoAcceso()">+ Crear acceso</button></div>
    ${pestanasModulo('accesos')}
    <div class="filter-grid">
      <label>Buscar<input id="filtro-accesos-texto" type="search" placeholder="Usuario, correo o deportista" value="${esc(filtro.texto)}" oninput="cambiarFiltro('accesos','texto',this.value)"></label>
      <label>Tipo de acceso<select onchange="cambiarFiltro('accesos','rol',this.value)">${opcionesFiltro(roles,filtro.rol)}</select></label>
      <label>Estado<select onchange="cambiarFiltro('accesos','estado',this.value)">${opcionesFiltro([['','Todos'],['activo','Activos'],['inactivo','Inactivos']],filtro.estado)}</select></label>
      <button class="btn sec clear-filter" onclick="limpiarFiltros('accesos')">Limpiar filtros</button>
    </div>
    <div class="card"><p class="sub">${lista.length} de ${S.usuarios.length} accesos</p>${lista.length?lista.map(usuario=>{
      const vinculados=(usuario.alumno_ids||[]).map(id=>S.al.find(a=>a.id===id)).filter(Boolean);
      return`<div class="r access-row"><div class="access-summary"><b>${g(usuario,'username')}</b><small>${g(usuario,'email')} · ${rolNombre(usuario.rol)}${vinculados.length?' · '+vinculados.map(nom).join(', '):''}</small><span class="p ${usuario.activo?'ok':'e'}">${usuario.activo?'Activo':usuario.desactivado_por_ficha_incompleta?'Inactivo · falta documento':'Inactivo'}</span></div>
        <div class="access-actions"><button class="btn sec" aria-label="Editar acceso" title="Editar acceso" onclick="editarAcceso(${usuario.id})">${icon('edit',15)}<span>Editar</span></button>${usuario.rol==='entrenador'?`<button class="btn sec" aria-label="Documentos del coach" title="Documentos del coach" onclick="gestionarDocumentosCoach(${usuario.id})">${icon('file',15)}<span>Documentos</span></button>`:''}<button class="btn sec" aria-label="Enviar clave temporal" title="Enviar clave temporal" onclick="restablecerContrasenaAcceso(${usuario.id})" ${usuario.activo?'':'disabled'}>${icon('key',15)}<span>Clave temporal</span></button><button class="btn sec" aria-label="Cambiar contraseña" title="Cambiar contraseña" onclick="editarContrasena(${usuario.id})">${icon('lock',15)}<span>Cambiar clave</span></button>${usuario.id===S.me.id?'':`<button class="btn sec" aria-label="Eliminar acceso" title="Eliminar acceso" onclick="eliminarAcceso(${usuario.id})">${icon('trash',15)}<span>Eliminar</span></button>`}</div></div>`;
    }).join(''):S.usuarios.length?'<p class="empty">No hay accesos que coincidan con los filtros.</p>':'<p class="empty">Todavía no hay cuentas de acceso.</p>'}</div>
    <p class="sub">Los deportistas ven su ficha. Los acudientes consultan solo los deportistas vinculados. Los coaches pueden revisar asistencia y evaluaciones.</p>`;
},
alumno(id){
  const a=S.al.find(x=>x.id==id);if(!a)return'<p class="empty">No encontré a ese deportista. <a href="#alumnos">Volver a deportistas</a></p>';
  const pendientes=datosPendientesAlumno(a);
  const e=est(a),pe=puedeEditar(),puedeAsignar=['administrador','colaborador'].includes(S.me.rol),puedeEliminar=['administrador','colaborador'].includes(S.me.rol),f=g(a,'fecha_nacimiento'),edad=f?Math.floor((Date.now()-new Date(f))/315576e5)+' años · ':'';
  const membresias=S.su.filter(s=>s.alumno_id==a.id).sort((x,y)=>String(y.fecha_fin).localeCompare(String(x.fecha_fin)));
  const asi=S.as.filter(x=>x.alumno_id==a.id).sort((p,q)=>String(q.fecha).localeCompare(String(p.fecha))),ev=evs(a.id),medidas=medidasPorAlumno(a.id);
  return`<a href="#alumnos" style="color:var(--b);font-weight:600;text-decoration:none">Volver a deportistas</a>
  <div class="top" style="margin-top:10px"><div><h1>${nom(a)}</h1><p class="sub">${g(a,'categoria')} · ${edad}Doc. ${g(a,'documento')||'Pendiente'}${act(a)?'':' · Inactivo'}</p>${pendientes.length?`<p class="p w" role="status">⚠ Datos pendientes: ${esc(pendientes.join(', '))}</p>`:''}</div><div>${S.me.rol==='administrador'&&puedeCobrarAlumno(a.id)?`<button class="btn" onclick="cobrar(${a.id})">Cobrar</button>`:''}${puedeAsignar?` <button class="btn" onclick="asignarPlan(${a.id})">Asignar plan</button>`:''}${pe?` <button class="btn sec" onclick="gestionarDocumentosAlumno(${a.id})">Documentación</button> <button class="btn sec" onclick="editarAlumno(${a.id})">Editar datos</button> <button class="btn sec" onclick="estadoAlumno(${a.id},${!act(a)})">${act(a)?'Desactivar':'Activar'}</button>`:''}${puedeEliminar?` <button class="btn danger" onclick="eliminarDeportista(${a.id})">${icon('trash',15)} Eliminar deportista</button>`:''}</div></div>
  <div class="g"><div class="k"><b>${pctAs(asi)}%</b><span>Asistencia</span></div><div class="k"><span class="p ${e[1]}">${e[0]}</span><br><span>${e[2]}</span></div>${ev.length?`<div class="k hi"><b>${prom(ev[ev.length-1]).toFixed(1)}</b><span>Rendimiento (de 100)</span></div>`:''}</div>
  ${puedeAsignar?`<div class="card"><h2>Planes asignados</h2>${membresias.length?membresias.map(m=>{const p=plan(m.plan_id);return`<div class="r"><div><b>${p?planTxt(p):'Plan'}</b><small>${g(m,'fecha_inicio')} al ${g(m,'fecha_fin')} · Corte: día ${g(m,'corte_dia')||'sin configurar'} · ${g(m,'estado_pago')}</small></div><div><span class="p ${m.estado==='Activa'?'ok':'e'}">${g(m,'estado')}</span> <b>${$$(m.saldo_pendiente)}</b> <button class="btn sec" onclick="editarPlanAsignado(${m.id})">Corregir plan</button> <button class="btn sec" onclick="editarCorteSuscripcion(${m.id})">Editar corte</button>${S.me.rol==='administrador'&&puedeCobrarMembresia(m)?` <button class="btn sec" onclick="cobrar(${a.id},${m.id})">${m.estado==='Vencida'?'Renovar y cobrar':'Cobrar'}</button>`:''} <button class="btn sec" onclick="eliminarAsignacionPlan(${m.id})">Quitar</button></div></div>`}).join(''):'<p class="empty">Aún no tiene un plan asignado.</p>'}</div>`:''}
  <div class="card"><div class="top" style="margin:0"><h2>Rendimiento</h2>${S.ev===null?'':`<button class="btn" onclick="nuevaEval(${a.id})">+ Nueva evaluación</button>`}</div>${rend(a.id)}</div>
  <div class="card"><div class="top" style="margin:0"><h2>Medidas antropométricas</h2><button class="btn sec" onclick="nuevaMedida(${a.id})">+ Nueva medición</button></div>${medidas.length?medidas.map((medida,indice)=>{
    const anterior=medidas[indice-1];
    const cambio=(campo,decimals=1)=>{
      if(!anterior)return '';
      const diferencia=Number(medida[campo])-Number(anterior[campo]);
      return ` · ${diferencia>0?'▲ +':''}${diferencia<0?'▼ ':''}${Math.abs(diferencia).toFixed(decimals)}`;
    };
    return`<div class="r"><div><b>${fechaCorta(g(medida,'fecha'))}</b><small>Estatura ${Number(medida.estatura_cm).toFixed(1)} cm${cambio('estatura_cm')} · Peso ${Number(medida.peso_kg).toFixed(1)} kg${cambio('peso_kg')} · Grasa ${Number(medida.masa_grasa_pct).toFixed(1)} %${cambio('masa_grasa_pct')} · IMC ${Number(medida.imc).toFixed(2)}${cambio('imc',2)}</small>${medida.observaciones?`<small>${g(medida,'observaciones')}</small>`:''}</div></div>`;
  }).join(''):'<p class="empty">Aún no hay mediciones antropométricas.</p>'}</div>
  <div class="card"><h2>Datos</h2><div class="r"><span>Acudiente</span><span>${g(a,'nombre_acudiente')||'—'}</span></div><div class="r"><span>WhatsApp del acudiente</span><span>${g(a,'telefono_acudiente')||'—'}</span></div><div class="r"><span>Teléfono del deportista</span><span>${g(a,'telefono')||'—'}</span></div><div class="r"><span>Fecha de ingreso</span><span>${g(a,'fecha_ingreso')||'—'}</span></div></div>
  <div class="card"><h2>Últimas asistencias</h2>${asi.length?asi.slice(0,10).map(x=>`<div class="r"><span>${g(x,'fecha')}</span><span class="p ${x.presente===false?'e':'ok'}">${x.presente===false?'Faltó':'Asistió'}</span></div>`).join(''):'<p class="empty">Aún no hay asistencias registradas.</p>'}</div>`;
},
asistencia(){
  const todasCategorias=cats();
  const categoriasSeleccionadas=asCs.length?asCs:todasCategorias;
  const sesionesCategorias=categoriasSeleccionadas.map(categoria=>({
    categoria,
    sesiones:S.sesiones.filter(item=>item.categoria===categoria&&String(item.fecha_hora).slice(0,10)===asF),
  })).filter(item=>item.sesiones.length);
  for(const item of sesionesCategorias){
    const seleccion=asSesiones[item.categoria];
    if(seleccion&&!item.sesiones.some(sesion=>String(sesion.id)===String(seleccion)))asSesiones[item.categoria]='';
    if(asSesiones[item.categoria]===undefined)asSesiones[item.categoria]=item.sesiones.length===1?String(item.sesiones[0].id):'';
  }
  const alumnos=S.al.filter(a=>act(a)&&categoriasSeleccionadas.includes(g(a,'categoria')));
  const selectoresSesion=sesionesCategorias.map(item=>`<label>Sesión · ${esc(item.categoria)}<select onchange="seleccionarSesionAsistencia(${todasCategorias.indexOf(item.categoria)},this.value)"><option value="">Registro manual por fecha</option>${item.sesiones.map(sesion=>`<option value="${sesion.id}" ${String(sesion.id)===String(asSesiones[item.categoria])?'selected':''}>${new Intl.DateTimeFormat('es-CO',{hour:'numeric',minute:'2-digit'}).format(new Date(sesion.fecha_hora))} · ${g(sesion,'coach')||'Sin coach asignado'}</option>`).join('')}</select></label>`).join('');
  const sesionesMarcadas=sesionesCategorias.filter(item=>asSesiones[item.categoria]).length;
  return`<h1>Asistencia</h1><p class="sub">Marca quién vino al entrenamiento</p>
  <div class="f"><label>Fecha<input type="date" value="${asF}" onchange="cambiarFechaAsistencia(this.value)"></label></div>
  <fieldset class="link-fieldset"><legend>Categorías</legend><div class="check-list">
    <label class="check-option"><input type="checkbox" ${asCs.length?'':'checked'} onchange="seleccionarTodasCategoriasAsistencia(this.checked)"><span>Todas las categorías</span></label>
    ${todasCategorias.map(categoria=>`<label class="check-option"><input type="checkbox" value="${esc(categoria)}" ${asCs.includes(categoria)?'checked':''} onchange="seleccionarCategoriaAsistencia(this.value,this.checked)"><span>${esc(categoria)}</span></label>`).join('')}
  </div><small>Selecciona una o varias categorías; si eliges “Todas”, se incluyen todas.</small></fieldset>
  ${selectoresSesion?`<div class="f">${selectoresSesion}</div><p class="sub">${sesionesMarcadas} sesión(es) asociada(s); las categorías restantes se registrarán por fecha.</p>`:''}
  <div class="card">${alumnos.length?alumnos.map(a=>`<label class="r" style="margin:0"><span>${nom(a)}<small>${g(a,'categoria')}</small></span><input type="checkbox" data-al="${a.id}" ${chk(a.id)} style="width:22px;height:22px"></label>`).join(''):'<p class="empty">No hay deportistas en las categorías seleccionadas.</p>'}</div>
  ${alumnos.length?'<button class="btn" onclick="guardarAsistencia()">Guardar asistencia</button>':''}`;
},
planes(){
  const administrador=S.me.rol==='administrador',gestionarAsignaciones=['administrador','colaborador'].includes(S.me.rol);
  return`<div class="top"><div><h1>Planes</h1><p class="sub">Mensualidades que ofrece la escuela</p></div>${administrador?'<button class="btn" onclick="nuevoPlan()">+ Nuevo plan</button>':''}</div>
  <div class="card">${S.pl.length?S.pl.map(p=>{
    const asignaciones=S.su.filter(item=>item.plan_id==p.id);
    return`<section class="plan-card"><div class="r"><div><b>${g(p,'nombre')}</b> <span class="p ${p.activo===false?'e':'ok'}">${p.activo===false?'Inactivo':'Activo'}</span><small>${g(p,'duracion_dias')||30} días${g(p,'descripcion')?' · '+g(p,'descripcion'):''}</small></div><div><b>${$$(g(p,'precio'))}</b>${administrador?` <button class="btn sec" onclick="editarPlan(${p.id})">Editar</button> <button class="btn sec" onclick="clonarPlan(${p.id})">Clonar</button> <button class="btn sec" onclick="cambiarEstadoPlan(${p.id},${p.activo===false})">${p.activo===false?'Activar':'Desactivar'}</button> <button class="btn sec" onclick="eliminarPlan(${p.id})">Eliminar</button>`:''}</div></div>
      ${gestionarAsignaciones?`<details class="plan-assignments"><summary>Deportistas asignados (${asignaciones.length})</summary>${asignaciones.length?asignaciones.map(s=>{
        const alumno=S.al.find(item=>item.id==s.alumno_id);
        return`<div class="r"><div><b>${alumno?nom(alumno):'Deportista no disponible'}</b><small>${s.fecha_inicio} al ${s.fecha_fin} · ${g(s,'estado')} · ${g(s,'estado_pago')}</small></div><button class="btn sec" onclick="eliminarAsignacionPlan(${s.id})">Quitar</button></div>`;
      }).join(''):'<p class="empty">Este plan aún no tiene deportistas asignados.</p>'}</details>`:''}
    </section>`;
  }).join(''):'<p class="empty">Crea tu primer plan, por ejemplo “Mensual 2 días”.</p>'}</div>`;
},
pagos(){
  const administrador=S.me.rol==='administrador';
  const filtro=filtros.pagos;
  const pc=porCobrar().filter(({a,s})=>coincide(
    filtro.texto,nom(a),a.documento,s?g(plan(s.plan_id),'nombre'):'',
  ));
  const pagosFiltrados=[...S.pa].sort((a,b)=>b.id-a.id).filter(p=>{
    const alumno=S.al.find(x=>x.id==alDe(p));
    return coincide(filtro.texto,alumno&&nom(alumno),alumno?.documento,p.metodo_pago,p.referencia,p.monto)
      &&(!filtro.metodo||p.metodo_pago===filtro.metodo)
      &&(!filtro.desde||String(p.fecha_pago)>=filtro.desde)
      &&(!filtro.hasta||String(p.fecha_pago)<=filtro.hasta);
  });
  const hayFiltroPagos=Object.values(filtro).some(Boolean);
  const rec=hayFiltroPagos?pagosFiltrados:pagosFiltrados.slice(0,15);
  const solicitudes=(S.solicitudes_pago||[]).filter(item=>coincide(
    filtro.texto,item.alumno,item.usuario,item.plan,item.referencia,item.medio_pago,item.monto,
  ));
  return`<div class="top"><div><h1>Pagos</h1><p class="sub">Mensualidades y cobranza</p></div>${administrador?'<div class="student-actions"><button class="btn sec" onclick="editarNumeroPago()">Editar número receptor</button><button class="btn" onclick="elegirAlumno()">+ Registrar pago</button></div>':''}</div>
  <div class="filter-grid payment-filters">
    <label>Buscar<input id="filtro-pagos-texto" type="search" placeholder="Deportista, documento o referencia" value="${esc(filtro.texto)}" oninput="cambiarFiltro('pagos','texto',this.value)"></label>
    <label>Método<select onchange="cambiarFiltro('pagos','metodo',this.value)">${opcionesFiltro([['','Todos'],...METODOS.map(m=>[m,m])],filtro.metodo)}</select></label>
    <label>Desde<input type="date" value="${esc(filtro.desde)}" onchange="cambiarFiltro('pagos','desde',this.value)"></label>
    <label>Hasta<input type="date" value="${esc(filtro.hasta)}" onchange="cambiarFiltro('pagos','hasta',this.value)"></label>
    <button class="btn sec clear-filter" onclick="limpiarFiltros('pagos')">Limpiar filtros</button>
  </div>
  <p class="filter-help">La búsqueda también revisa cobros pendientes y solicitudes de pago; método y fechas filtran pagos registrados.</p>
  ${administrador?panelSolicitudesPago(solicitudes):''}
  <div class="card"><h2>Por cobrar (${pc.length})</h2>${pc.length?pc.map(x=>`<div class="r"><div>${nom(x.a)}<small>${x.s?g(plan(x.s.plan_id),'nombre')+' · ':''}${x.e[2]}</small></div><div><span class="p ${x.e[1]}">${x.e[0]}</span>${administrador?` <button class="btn" onclick="cobrar(${x.a.id},${x.s?x.s.id:'null'})">${x.s?.estado==='Vencida'?'Renovar y cobrar':'Cobrar'}</button>`:''} <a class="btn sec" target="_blank" rel="noopener" href="${wa(x.a)}">WhatsApp</a></div></div>`).join(''):'<p class="empty">Nadie tiene pagos pendientes.</p>'}</div>
  <div class="card"><h2>${hayFiltroPagos?'Pagos encontrados':'Últimos pagos'} (${rec.length})</h2>${rec.length?rec.map(p=>{const a=S.al.find(x=>x.id==alDe(p));return`<div class="r"><div>${a?nom(a):'Deportista'}<small>${g(p,'metodo_pago')} · ${g(p,'fecha_pago')}</small></div><div><b>${$$(monto(p))}</b> <button class="btn sec" onclick="recibo(${p.id})">Recibo</button></div></div>`}).join(''):S.pa.length?'<p class="empty">No hay pagos que coincidan con los filtros.</p>':'<p class="empty">Todavía no hay pagos registrados.</p>'}</div>`;
},
'configuracion-pago'(){
  return`<div class="top"><div><h1>Medios de pago</h1><p class="sub">Pago electrónico y verificación de soportes</p></div><button class="btn" onclick="editarNumeroPago()">Editar número</button></div>
    <div class="card"><h2>NEQUI o DAVIPLATA</h2><p>El cliente realiza el pago al número:</p><p class="metric-card"><b>${esc(numeroPago())}</b></p><p class="sub">Después del pago debe adjuntar el soporte en su cuenta. La administración verifica cada comprobante antes de confirmar el pago.</p></div>`;
},
horas(){
  const administrador=S.me.rol==='administrador';
  const coachesActivos=(S.usuarios||[]).filter(usuario=>usuario.rol==='entrenador'&&usuario.activo);
  const resumen=S.resumen_horas||{horas_programadas:0,horas_trabajadas:0,diferencia:0,detalle:[]};
  const horarios=S.horarios_coach||[];
  const diasSemana=['Lunes','Martes','Miércoles','Jueves','Viernes','Sábado','Domingo'];
  const sesionesVigentes=[...(S.sesiones||[])]
    .filter(sesion=>{
      const fecha=String(sesion.fecha_hora).slice(0,10);
      return fecha>=hoy()&&fecha>=desdeHorasCoach&&fecha<=hastaHorasCoach
        &&(administrador||sesion.coach_id===S.me.id);
    })
    .sort((a,b)=>String(a.fecha_hora).localeCompare(String(b.fecha_hora)));
  const registros=S.horas_trabajadas||[];
  const panelHorarios=`<div class="card"><div class="section-heading"><div><h2>${administrador?'Asignación semanal de categorías':'Mis categorías asignadas'}</h2><p class="sub">Configura la disponibilidad semanal de cada coach para organizar horarios y sesiones.</p></div>${administrador?'<button class="btn" onclick="formularioHorarioCoach()">+ Asignar horario</button>':''}</div>${horarios.length?horarios.map(horario=>`<div class="r"><div><b>${administrador?`${g(horario,'coach')} · `:''}${g(horario,'categoria')}</b><small>${diasSemana[Number(horario.dia_semana)]||'Día sin configurar'} · ${g(horario,'hora_inicio').slice(0,5)}–${g(horario,'hora_fin').slice(0,5)}</small></div>${administrador?`<div><button class="btn sec" onclick="editarHorarioCoach(${horario.id})">Editar</button> <button class="btn sec" onclick="eliminarHorarioCoach(${horario.id})">Eliminar</button></div>`:''}</div>`).join(''):`<p class="empty">${administrador?'No hay disponibilidad semanal configurada. Asigna un horario para organizar la programación.':'Aún no tienes disponibilidad semanal configurada. Contacta a administración para organizarla.'}</p>`}</div>`;
  return`<div class="top"><div><h1>Control de horas de coaches</h1><p class="sub">El tiempo simultáneo se cuenta una sola vez, aunque incluya varias categorías; el pago se calcula por las horas reales del coach.</p></div><button class="btn" onclick="formularioHoraTrabajada()">+ Registrar horas trabajadas</button></div>
    ${panelHorarios}
    ${administrador?`<div class="card"><h2>Valor hora por coach</h2><p class="sub">Define o actualiza la tarifa que se usa para calcular el valor pagado en el rango del reporte.</p>${coachesActivos.length?coachesActivos.map(coach=>`<div class="r"><div><b>${g(coach,'username')}</b><small>Valor actual: ${$$(Number(coach.valor_hora||0))} por hora</small></div><button class="btn sec" onclick="editarValorHoraCoach(${coach.id})">Editar valor hora</button></div>`).join(''):'<p class="empty">No hay coaches activos.</p>'}</div>`:''}
    <div class="card"><h2>Sesiones vigentes · ${sesionesVigentes.length}</h2><p class="sub">Asigna el coach y la duración editando cada sesión. Cuando varias categorías coinciden en horario para el mismo coach, el tiempo del comparativo se contabiliza una sola vez.</p>${sesionesVigentes.length?sesionesVigentes.map(sesion=>`<div class="r"><div><b>${g(sesion,'categoria')} · ${fechaSesion(sesion.fecha_hora)}</b><small>${g(sesion,'coach')||'Sin coach asignado'} · ${Number(sesion.duracion_minutos||60)} minutos programados</small></div>${administrador?`<button class="btn sec" onclick="editarSesion(${sesion.id})">${sesion.coach_id?'Editar sesión':'Asignar coach'}</button>`:''}</div>`).join(''):'<p class="empty">No hay sesiones vigentes en este rango. Programa sesiones para calcular las horas previstas.</p>'}</div>
    <div class="card"><h2>Comparativo de horas</h2><div class="f"><label>Desde<input type="date" value="${esc(desdeHorasCoach)}" onchange="cambiarRangoHorasCoach('desde',this.value)"></label><label>Hasta<input type="date" value="${esc(hastaHorasCoach)}" onchange="cambiarRangoHorasCoach('hasta',this.value)"></label></div>
      <div class="metrics-grid"><div class="metric-card"><span>Horas programadas</span><b>${Number(resumen.horas_programadas||0).toFixed(2)}</b></div><div class="metric-card"><span>Horas trabajadas</span><b>${Number(resumen.horas_trabajadas||0).toFixed(2)}</b></div><div class="metric-card featured"><span>Diferencia (trabajadas − programadas)</span><b>${Number(resumen.diferencia||0).toFixed(2)}</b></div><div class="metric-card"><span>Valor a pagar</span><b>${$$(Number(resumen.valor_pagado||0))}</b></div></div>
      ${resumen.detalle?.length?`<div class="hours-table"><div class="hours-table-head"><b>Coach</b><b>Categorías</b><b>Bloques programados</b><b>Horas trabajadas</b><b>Valor/hora</b><b>Pago por tiempo real</b><b>Diferencia</b></div>${resumen.detalle.map(item=>`<div class="hours-table-row"><span>${g(item,'coach')}</span><span>${g(item,'categoria')}</span><span>${Number(item.sesiones_programadas||0)} bloques · ${Number(item.horas_programadas).toFixed(2)} h</span><span>${Number(item.horas_trabajadas).toFixed(2)} h</span><span>${$$(Number(item.valor_hora||0))}</span><b>${$$(Number(item.valor_pagado||0))}</b><span class="p ${item.diferencia<0?'w':'ok'}">${Number(item.diferencia).toFixed(2)} h</span></div>`).join('')}</div>`:'<p class="empty">No hay sesiones asignadas ni reportes en este rango.</p>'}
    </div>
    <div class="card"><h2>Registro de trabajo (${registros.length})</h2>${registros.length?registros.map(item=>`<div class="r"><div><b>${g(item,'coach')} · ${g(item,'categoria')}</b><small>${fechaCorta(g(item,'fecha'))} · ${g(item,'hora_inicio').slice(0,5)}–${g(item,'hora_fin').slice(0,5)} · ${Number(item.horas).toFixed(2)} h</small><small>Registró: ${g(item,'registrado_por')}${item.observacion?' · '+g(item,'observacion'):''}</small></div><button class="btn sec" onclick="editarHorasTrabajadas(${item.id})">Editar</button></div>`).join(''):'<p class="empty">No hay horas registradas en este rango.</p>'}</div>`;
},
finanzas(){
  const resumen=S.resumen_financiero||{ingresos:0,gastos:0,resultado_neto:0,por_categoria:[]};
  const movimientos=S.movimientos_financieros||[];
  const tab=vistaApp.pestañas.finanzas;
  const lista=tab==='resumen'?movimientos:movimientos.filter(item=>item.tipo===(tab==='ingresos'?'Ingreso':'Gasto'));
  const tipoNuevo=tab==='gastos'?'Gasto':'Ingreso';
  const etiquetaNuevo=tab==='gastos'?'gasto':'ingreso';
  const accionesMovimiento=item=>item.bloqueado
    ?'<span class="p w" title="Pago confirmado por Wompi; se conserva para trazabilidad">Wompi · protegido</span>'
    :`${item.pago_id!=null||item.solicitud_kit_id!=null?'<span class="p ok">Automático</span>':''}<div class="finance-movement-actions"><button class="btn sec" onclick="editarMovimiento(${item.id})">Editar</button><button class="btn sec" onclick="eliminarMovimiento(${item.id})">Eliminar</button></div>`;
  const contenidoResumen=tab==='resumen'
    ?`<div class="metrics-grid"><div class="metric-card"><span>Ingresos</span><b>${$$(resumen.ingresos)}</b></div><div class="metric-card"><span>Gastos</span><b>${$$(resumen.gastos)}</b></div><div class="metric-card featured"><span>Resultado neto</span><b>${$$(resumen.resultado_neto)}</b></div></div>
      <div class="card"><h2>Totales por clasificación</h2>${resumen.por_categoria.length?resumen.por_categoria.map(item=>`<div class="r"><div><b>${g(item,'categoria')}</b><small>${g(item,'tipo')}</small></div><b>${$$(item.total)}</b></div>`).join(''):'<p class="empty">Los ingresos de pagos aparecerán automáticamente y puedes registrar aquí los demás ingresos y gastos.</p>'}</div>`
    :'';
  return`<div class="top"><div><h1>Ingresos y gastos</h1><p class="sub">Clasificación práctica · NIIF Grupo 3</p></div>${tab==='resumen'?'<button class="btn" onclick="nuevoMovimiento()">+ Registrar movimiento</button>':''}</div>
    ${pestanasModulo('finanzas')}${contenidoResumen}
    <div class="card"><div class="section-heading"><h2>${tab==='resumen'?'Movimientos':tab==='ingresos'?'Ingresos':'Gastos'} (${lista.length})</h2>${tab==='resumen'?'':`<button class="btn" onclick="nuevoMovimiento('${tipoNuevo}')">+ Registrar ${etiquetaNuevo}</button>`}</div>${lista.length?lista.map(item=>`<div class="r"><div><b>${g(item,'tipo')} · ${$$(item.monto)}</b><small>${g(item,'fecha')} · ${g(item,'categoria')} · ${g(item,'concepto')}</small>${item.referencia?`<small>${g(item,'referencia')}</small>`:''}</div>${accionesMovimiento(item)}</div>`).join(''):`<p class="empty">${tab==='gastos'?'Aún no hay gastos registrados. Usa “Registrar gasto” para agregar uno.':tab==='ingresos'?'Aún no hay ingresos registrados. Usa “Registrar ingreso” para agregar uno; los pagos asociados se reflejan desde su origen.':'Aún no hay movimientos para esta sección.'}</p>`}</div>`;
},
reportes(){
  const ms=[...Array(6)].map((_,i)=>{const d=new Date();d.setMonth(d.getMonth()-5+i,1);return d.toISOString().slice(0,7)});
  const tot=ms.map(m=>S.pa.filter(p=>mes(p)==m).reduce((s,p)=>s+monto(p),0)),mx=Math.max(...tot,1);
  const deportistas=S.al;
  const individual=vistaApp.pestañas.reportes==='individual';
  return`<div class="top"><div><h1>Reportes</h1><p class="sub">Informes consolidados e individuales de deportistas</p></div>${individual?'':`<button class="btn" onclick="descargarReporte()">Descargar consolidado</button>`}</div>
  ${pestanasModulo('reportes')}
  ${individual
    ?`<div class="card"><h2>Reporte individual</h2>${deportistas.length?`<label>Deportista<select id="reporte-individual">${deportistas.map(item=>`<option value="${item.id}">${nom(item)} · ${g(item,'documento')}</option>`).join('')}</select></label><button class="btn" onclick="descargarReporte(document.querySelector('#reporte-individual').value)">Descargar reporte individual</button>`:'<p class="empty">No hay deportistas activos.</p>'}</div>`
    :`<div class="card"><h2>Ingresos de los últimos 6 meses</h2>${ms.map((m,i)=>bar(m,100*tot[i]/mx,$$(tot[i]))).join('')}</div>
      ${S.me.rol==='administrador'&&S.resumen_financiero?`<div class="card"><h2>Resultado financiero · NIIF Grupo 3</h2><div class="r"><span>Ingresos</span><b>${$$(S.resumen_financiero.ingresos)}</b></div><div class="r"><span>Gastos</span><b>${$$(S.resumen_financiero.gastos)}</b></div><div class="r"><span>Resultado neto</span><b>${$$(S.resumen_financiero.resultado_neto)}</b></div></div>`:''}
      <div class="card"><h2>Asistencia por categoría</h2>${cats().map(c=>{const ids=S.al.filter(a=>g(a,'categoria')==c).map(a=>a.id),v=pctAs(S.as.filter(x=>ids.includes(x.alumno_id)));return bar(c,v,v+'%')}).join('')}</div>`}`;
}};

function listaNotificaciones(){
  const items=[];
  const rol=S.me.rol;
  if(rol==='administrador'){
    const pagos=S.solicitudes_pago||[];
    const compras=S.solicitudes_kit||[];
    if(pagos.length)items.push({href:'#pagos',titulo:'Pagos por revisar',detalle:'Revisa comprobantes de mensualidad.',cantidad:pagos.length});
    if(compras.length)items.push({href:'#kits',titulo:'Compras de kits y accesorios',detalle:'Revisa los soportes de compra.',cantidad:compras.length});
  }
  if(['administrador','colaborador'].includes(rol)){
    const vencimientos=S.su.filter(item=>{
      const restante=dias(String(item.fecha_fin));
      return Number(item.saldo_pendiente)>0&&restante>=0&&restante<=5;
    });
    if(vencimientos.length)items.push({
      href:'#pagos',
      titulo:'Pagos próximos a vencer',
      detalle:`${vencimientos.length} saldo(s) vencen en los próximos cinco días.`,
      cantidad:vencimientos.length,
    });
  }
  if(['alumno','acudiente'].includes(rol)){
    const vencimientos=S.obligaciones.filter(item=>{
      const restante=dias(String(item.fecha_fin));
      return Number(item.saldo_pendiente)>0&&restante>=0&&restante<=5;
    });
    const solicitudesPago=S.mis_solicitudes_pago.filter(item=>item.estado==='Pendiente');
    const compras=S.mis_kits.filter(item=>item.estado==='Pendiente');
    if(vencimientos.length)items.push({
      href:'#cobros',
      titulo:'Mensualidades próximas',
      detalle:`${vencimientos.length} pago(s) vencen en los próximos cinco días.`,
      cantidad:vencimientos.length,
    });
    if(solicitudesPago.length)items.push({
      href:'#cobros',
      titulo:'Comprobantes en revisión',
      detalle:'Te avisaremos cuando administración revise el pago.',
      cantidad:solicitudesPago.length,
    });
    if(compras.length)items.push({
      href:'#kits',
      titulo:'Compras en revisión',
      detalle:'Hay soportes de compra pendientes de validar.',
      cantidad:compras.length,
    });
    const pagosAprobados=S.mis_solicitudes_pago.filter(item=>{
      if(item.estado!=='Aprobada'||!item.revisado_en)return false;
      const revisado=Date.parse(item.revisado_en);
      const antiguedad=Date.now()-revisado;
      return Number.isFinite(revisado)&&antiguedad>=0&&antiguedad<=30*24*60*60*1000;
    });
    for(const item of pagosAprobados){
      const alumno=S.al.find(deportista=>deportista.id===item.alumno_id);
      items.push({
        href:'#cobros',
        titulo:'Pago aprobado',
        detalle:`${g(item,'plan')} · ${alumno?nom(alumno):'Deportista'} · ${$$(item.monto)} · ${fechaCorta(String(item.revisado_en).slice(0,10))}`,
        cantidad:1,
      });
    }
  }
  return items;
}
const cantidadNotificaciones=()=>listaNotificaciones().reduce((suma,item)=>suma+item.cantidad,0);
function contenidoBotonNotificaciones(){
  const total=cantidadNotificaciones();
  return`${icon('bell',17)}<span>Alertas</span>${total?`<span class="notification-count">${total>99?'99+':total}</span>`:''}`;
}
function botonNotificaciones(id){
  const total=cantidadNotificaciones();
  return`<button id="${id}" class="mobile-action notification-button notification-trigger" type="button" aria-label="Notificaciones${total?`: ${total} pendientes`:''}" aria-expanded="${vistaApp.notificacionesAbiertas}" onclick="alternarNotificaciones()">${contenidoBotonNotificaciones()}</button>`;
}
function contenidoNotificaciones(){
  const items=listaNotificaciones();
  return`<div class="notification-panel-heading"><h2>Notificaciones</h2><button type="button" class="notification-close" aria-label="Cerrar notificaciones" onclick="alternarNotificaciones()">×</button></div>${items.length?items.map(item=>`<a href="${item.href}" onclick="cerrarNotificaciones()"><span><b>${item.titulo}</b><small>${item.detalle}</small></span><span class="p w">${item.cantidad}</span></a>`).join(''):'<p class="notification-empty">No tienes notificaciones pendientes.</p>'}`;
}
function alternarNotificaciones(){
  vistaApp.notificacionesAbiertas=!vistaApp.notificacionesAbiertas;
  render();
}
function cerrarNotificaciones(){
  vistaApp.notificacionesAbiertas=false;
  render();
}
function sincronizarMenuMovil(){
  const side=$('#side'),backdrop=$('#mobile-nav-backdrop'),toggle=$('#mobile-menu-toggle');
  const movil=innerWidth<900,abierto=movil&&vistaApp.menuMovilAbierto;
  const temaMovil=$('#mobile-theme-toggle');
  if(side) {
    side.classList.toggle('mobile-open',abierto);
    side.setAttribute('aria-hidden',String(movil&&!abierto));
  }
  document.body.classList.toggle('desktop-nav-expanded',!movil&&vistaApp.menuEscritorioExpandido);
  if(backdrop)backdrop.hidden=!abierto;
  if(temaMovil)temaMovil.hidden=!S.me.rol;
  if(toggle){
    toggle.hidden=!S.me.rol||!movil;
    toggle.setAttribute('aria-expanded',String(abierto));
    toggle.setAttribute('aria-label',abierto?'Cerrar menú':'Abrir menú');
  }
  document.body.classList.toggle('mobile-nav-open',abierto);
}
function alternarMenuMovil(){
  vistaApp.menuMovilAbierto=!vistaApp.menuMovilAbierto;
  sincronizarMenuMovil();
}
function cerrarMenuMovil(){
  vistaApp.menuMovilAbierto=false;
  sincronizarMenuMovil();
}
function expandirMenuEscritorio(expandido){
  if(innerWidth<900||!S.me.rol)return;
  clearTimeout(temporizadorMenuEscritorio);
  vistaApp.menuEscritorioExpandido=expandido;
  sincronizarMenuMovil();
}
function programarCierreMenuEscritorio(respetarFoco=true){
  clearTimeout(temporizadorMenuEscritorio);
  temporizadorMenuEscritorio=setTimeout(()=>{
    const side=$('#side');
    if(!side?.matches(':hover')&&(!respetarFoco||!side?.contains(document.activeElement))){
      expandirMenuEscritorio(false);
    }
  },420);
}
function skeletonInicio(){
  return`<section class="dashboard-hero skeleton-screen"><div class="skeleton-block skeleton-heading"></div><div class="skeleton-block skeleton-copy"></div></section>
    <div class="metrics-grid">${Array.from({length:4},()=>'<div class="skeleton-card skeleton-block"></div>').join('')}</div>
    <div class="card skeleton-screen"><div class="skeleton-block skeleton-heading"></div>${Array.from({length:4},()=>'<div class="skeleton-row skeleton-block"></div>').join('')}</div>`;
}
function render(){
  sincronizarMenuMovil();
  const mobileNotifications=$('#mobile-notifications');
  if(mobileNotifications){
    const totalNotificaciones=cantidadNotificaciones();
    mobileNotifications.hidden=!S.me.rol||S.demo;
    mobileNotifications.innerHTML=contenidoBotonNotificaciones();
    mobileNotifications.setAttribute('aria-expanded',String(vistaApp.notificacionesAbiertas));
    mobileNotifications.setAttribute('aria-label',`Notificaciones${totalNotificaciones?`: ${totalNotificaciones} pendientes`:''}`);
  }
  const notificationPanel=$('#notification-panel');
  if(notificationPanel){
    notificationPanel.innerHTML=contenidoNotificaciones();
    notificationPanel.hidden=!vistaApp.notificacionesAbiertas||!S.me.rol||S.demo;
  }
  if(!S.me.rol&&!S.demo){
    $('#v').classList.remove('dashboard-view');
    $('#side').innerHTML='<div class="logo">FVC<b>.</b><small>Volleyball Club Noeud Sportif</small></div>';
    $('#bn').innerHTML='';
    $('#v').innerHTML=skeletonInicio();
    return;
  }
  const rol=S.me.rol;
  if(['alumno','acudiente'].includes(rol)){
    $('#v').classList.remove('dashboard-view');
    const esCuenta=location.hash==='#cuenta';
    const [vista,deportistaId]=location.hash.slice(1).split('/');
    const esKits=vista==='kits';
    const seccion=vista==='cobros'
      ?'cobros'
      :['sesiones','asistencia'].includes(vista)
        ?'sesiones'
        :'rendimiento';
    const nav=[
      ['rendimiento','chart','Rendimiento'],
      ['cobros','wallet','Cobros'],
      ['sesiones','calendar','Sesiones y asistencia'],
      NAV_KITS,
      NAV_CUENTA,
    ];
    const url=n=>n[0]==='cuenta'?'#cuenta':`#${n[0]}${deportistaId?'/'+encodeURIComponent(deportistaId):''}`;
    const activa=n=>n[0]===(esCuenta?'cuenta':esKits?'kits':seccion);
    const enlaces=nav.map(n=>`<a data-p="${n[0]}" href="${url(n)}" class="${activa(n)?'on':''}" title="${n[2]}">${icon(n[1])}<span class="nav-label">${n[2]}</span></a>`).join('');
    $('#side').innerHTML=`<div class="logo">FVC<b>.</b><small>Mi espacio</small></div>${botonNotificaciones('desktop-notifications')}${enlaces}<div class="side-user">${g(S.me,'username')}<br>${rolNombre(S.me.rol)}</div>${botonTema()}<a class="out" onclick="salir()" title="Cerrar sesión">${icon('logout')}<span class="nav-label">Cerrar sesión</span></a>`;
    $('#bn').innerHTML=nav.map(n=>`<a href="${url(n)}" class="${activa(n)?'on':''}">${icon(n[1])}<span>${n[2]}</span></a>`).join('');
    $('#v').innerHTML=(S.error?`<div class="card" role="alert">${esc(S.error)}</div>`:'')+(esCuenta?P.cuenta():esKits?P.kits():P.portal(deportistaId,seccion));
    return;
  }

  const [requested,arg]=(location.hash.slice(1)||'inicio').split('/');
  const items=rol==='administrador'
    ? [...NAV,NAV_SESIONES,NAV_HORAS,NAV_KITS,NAV_FINANZAS,NAV_ACCESOS,NAV_PAGO_MANUAL]
    : rol==='entrenador'
      ? [...NAV.filter(item=>['inicio','alumnos','asistencia'].includes(item[0])),NAV_SESIONES,NAV_HORAS]
        : [...NAV];
  items.push(NAV_CUENTA);
  const p0=rol!=='administrador'&&requested==='accesos'
    ? 'inicio'
      : rol==='entrenador'&&!['inicio','alumnos','alumno','asistencia','sesiones','horas','cuenta'].includes(requested)
    ? 'inicio'
    : !['administrador','entrenador'].includes(rol)&&requested==='horas'
      ? 'inicio'
    : requested;
  const p=p0==='alumno'?'alumnos':p0;
  $('#v').classList.toggle('dashboard-view',p0==='inicio');
  const pendientes=rol==='administrador'?(S.solicitudes_pago||[]).length:0;
  const badge=n=>n[0]==='pagos'&&pendientes?`<span class="nav-count" aria-label="${pendientes} pagos pendientes de revisión">${pendientes}</span>`:'';
  const nav=items.map(n=>`<a data-p="${n[0]}" href="#${n[0]}" class="${n[0]===p?'on':''}" title="${n[2]}">${icon(n[1])}<span class="nav-label">${n[2]}</span>${badge(n)}</a>`).join('');
  const error=S.error?`<div class="card" role="alert">${esc(S.error)}</div>`:'';
  $('#side').innerHTML=`<div class="logo">FVC<b>.</b><small>Volleyball Club Noeud Sportif</small></div>${botonNotificaciones('desktop-notifications')}${nav}<div class="side-user">${g(S.me,'username')}<br>${rolNombre(S.me.rol)}</div>${botonTema()}<a class="out" onclick="salir()" title="Cerrar sesión">${icon('logout')}<span class="nav-label">Cerrar sesión</span></a>`;
  $('#bn').innerHTML=items.map(n=>`<a href="#${n[0]}" class="${n[0]===p?'on':''}">${icon(n[1])}<span>${n[2]}</span>${badge(n)}</a>`).join('');
  $('#v').innerHTML=(S.demo?'<div class="card" style="color:var(--w)">Modo demostración: no se pudo leer la API, así que estos datos son de ejemplo y no se guardan.</div>':'')+error+(P[p0]||P.inicio)(arg);
}
document.addEventListener('click',event=>{
  if(event.target.closest('[data-theme-toggle]'))cambiarTema();
  if(vistaApp.menuMovilAbierto&&event.target.closest('#side a[href^="#"]')){
    cerrarMenuMovil();
  }
  if(vistaApp.menuEscritorioExpandido&&event.target.closest('#side a[href^="#"]')){
    expandirMenuEscritorio(false);
  }
  if(vistaApp.notificacionesAbiertas&&!event.target.closest('.notification-trigger, .notification-panel')){
    vistaApp.notificacionesAbiertas=false;
    render();
  }
});
document.addEventListener('keydown',event=>{
  if(event.key==='Escape'&&vistaApp.menuMovilAbierto)cerrarMenuMovil();
  if(event.key==='Escape'&&vistaApp.menuEscritorioExpandido)expandirMenuEscritorio(false);
  if(event.key==='Escape'&&vistaApp.notificacionesAbiertas)cerrarNotificaciones();
});
document.addEventListener('pointermove',event=>{
  if(event.pointerType!=='mouse'&&event.pointerType!=='pen')return;
  if(innerWidth<900||!S.me.rol)return;
  const side=$('#side');
  if(event.clientX<=84){
    expandirMenuEscritorio(true);
  }else if(vistaApp.menuEscritorioExpandido&&!side?.matches(':hover')){
    programarCierreMenuEscritorio(false);
  }
});
document.querySelector('#side')?.addEventListener('focusin',()=>{
  if(innerWidth>=900)expandirMenuEscritorio(true);
});
document.querySelector('#side')?.addEventListener('focusout',()=>{
  if(innerWidth>=900)programarCierreMenuEscritorio();
});
addEventListener('resize',()=>{
  if(innerWidth>=900&&vistaApp.menuMovilAbierto)cerrarMenuMovil();
  if(innerWidth<900){
    clearTimeout(temporizadorMenuEscritorio);
    vistaApp.menuEscritorioExpandido=false;
  }
  sincronizarMenuMovil();
});
addEventListener('hashchange',()=>{
  cerrarMenuMovil();
  render();
  const pagina=location.hash.slice(1).split('/')[0];
  if(S.me.rol==='administrador'&&['pagos','configuracion-pago'].includes(pagina)){
    void actualizarSolicitudesPago();
  }
});
$('#kit-image-preview')?.addEventListener('close',()=>{
  const imagen=$('#kit-image-preview img');
  if(imagen){
    imagen.removeAttribute('src');
    imagen.alt='';
  }
});
Object.assign(window,{
  cobrar,
  editarAlumno,
  editarPlan,
  clonarPlan,
  elegirAlumno,
  cambiarEstadoPlan,
  eliminarPlan,
  estadoAlumno,
  eliminarDeportista,
  guardarAsistencia,
  nuevaEval,
  nuevaMedida,
  nuevoAlumno,
  asignarPlan,
  editarPlanAsignado,
  eliminarAsignacionPlan,
  nuevoAcceso,
  nuevoPlan,
  recibo,
  render,
  eliminarAcceso,
  restablecerContrasenaAcceso,
  gestionarDocumentosCoach,
  gestionarDocumentosAlumno,
  eliminarDocumentoAlumno,
  abrirArchivoProtegido,
  editarAcceso,
  editarContrasena,
  cambiarMiContrasena,
  guardarMiCuenta,
  pagarObligacion,
  editarCorteSuscripcion,
  editarValorHoraCoach,
  verComprobantePago,
  aprobarSolicitudPago,
  rechazarSolicitudPago,
  actualizarSolicitudesPago,
  cambiarMesCalendario,
  mesActualCalendario,
  cambiarMesSesiones,
  mesActualSesiones,
  seleccionarDiaSesion,
  cambiarVistaSesiones,
  cambiarFiltro,
  limpiarFiltros,
  toggleAsistenciaPortal,
  seleccionarEvaluacion,
  verComprobantePropio,
  verReciboPortal,
  actualizarPagosPortal,
  editarNumeroPago,
  seleccionarCategoriaAsistencia,
  seleccionarTodasCategoriasAsistencia,
  seleccionarSesionAsistencia,
  cambiarFechaAsistencia,
  nuevaSesion,
  editarSesion,
  eliminarSesion,
  descargarPlantillaDeportistas,
  importarDeportistas,
  gestionarRestriccionesAcceso,
  seleccionarDeportista,
  solicitarKit,
  ampliarImagenKit,
  nuevoProductoKit,
  editarProductoKit,
  editarPrecioKit,
  subirImagenProducto,
  eliminarImagenProducto,
  eliminarProductoKit,
  revisarSolicitudKit,
  actualizarEntregaKit,
  nuevoMovimiento,
  editarMovimiento,
  eliminarMovimiento,
  formularioHorarioCoach,
  editarHorarioCoach,
  eliminarHorarioCoach,
  formularioHoraTrabajada,
  editarHorasTrabajadas,
  cambiarRangoHorasCoach,
  seleccionarPestana,
  alternarMenuMovil,
  cerrarMenuMovil,
  alternarNotificaciones,
  cerrarNotificaciones,
  descargarReporte,
  salir,
});
Object.defineProperties(window,{
  asC:{configurable:true,get:()=>asCs.length===1?asCs[0]:'',set:value=>{asCs=value?[String(value)]:[]}},
  asF:{configurable:true,get:()=>asF,set:value=>{asF=value}},
});
render();
load().then(()=>{
  render();
  const loader=$('#app-loader');
  if(loader){
    loader.classList.add('is-hidden');
    setTimeout(()=>{loader.hidden=true},300);
  }
});
