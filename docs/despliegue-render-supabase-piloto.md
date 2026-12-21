# Piloto gratuito: Render, Supabase y Brevo

Esta configuración es solo para una prueba con datos ficticios. **No cargues
información real, documentos, fotos ni datos de menores.** Render Free usa
almacenamiento efímero y puede suspender el servicio por inactividad; Supabase
Free también puede pausar proyectos inactivos y sus cuotas y condiciones
pueden cambiar. No es un alojamiento con SLA ni un plan de respaldo.

## 1. Crear la base y el almacenamiento en Supabase

1. Crea un proyecto gratuito en [Supabase](https://supabase.com/). No restaures
   ni copies la base del club: deja que la aplicación cree sus tablas vacías.
2. En **Connect**, copia la URI de PostgreSQL del **Session pooler** y guárdala
   como el secreto `DATABASE_URL` en Render. Incluye la contraseña real del
   proyecto y codifica los caracteres especiales de la URI si es necesario.
3. En **Storage**, crea un bucket llamado `avatars` y déjalo **privado**.
   Limita la carga a 3 MB y a `image/jpeg`, `image/png` y `image/webp`.
   La aplicación sirve las imágenes solo después de comprobar la sesión y el
   acceso del usuario al deportista; no conviertas el bucket en público.
   Si ya existe el bucket creado como público siguiendo la guía anterior,
   cámbialo a privado antes de continuar. La aplicación rechaza operaciones
   de avatar mientras detecte el bucket como público.
4. Copia la URL del proyecto y la clave `service_role` para los secretos
   `SUPABASE_URL` y `SUPABASE_SERVICE_ROLE_KEY` de Render. La clave de servicio
   permite escribir en Storage y debe permanecer exclusivamente en el servidor.

Los documentos de deportistas y coaches continúan almacenándose en PostgreSQL.
El límite de la base gratuita es reducido: no uses archivos ni expedientes
reales en este piloto.

## 2. Preparar Brevo

1. Crea una cuenta en [Brevo](https://www.brevo.com/), verifica la dirección
   remitente y crea una clave de API transaccional.
2. No compartas la clave ni la guardes en el repositorio. Se ingresará como
   `BREVO_API_KEY` en el asistente de Render. La aplicación envía el correo
   mediante HTTPS; no requiere puertos SMTP salientes.

## 3. Crear el servicio Render

1. Sube el código al repositorio GitHub y conecta ese repositorio a Render.
   Desde Render selecciona **New > Blueprint** y elige este repositorio. El
   archivo raíz `render.yaml` define un servicio web Docker gratuito y pedirá
   `DATABASE_URL`, `BREVO_API_KEY`, `BREVO_SENDER_EMAIL`, `SUPABASE_URL` y
   `SUPABASE_SERVICE_ROLE_KEY`, además de `PAYMENT_ALERT_EMAIL`. Si el nombre
   `fvc-volleyball-club` ya está ocupado, cámbialo en `render.yaml`.
2. Si el panel no solicitó esos valores durante la creación, configúralos en
   **Environment** del servicio. No los incluyas en `render.yaml`, GitHub ni en
   mensajes de chat.
3. El Blueprint genera `SECRET_KEY`. Render proporciona el puerto y la URL
   pública automáticamente; los correos usan esa URL. Si luego agregas un
   dominio propio, define `APP_PUBLIC_URL`.
4. Espera el primer despliegue y abre la URL `.onrender.com` que muestra Render.
   En una base vacía, configura el primer administrador desde la pantalla de
   ingreso.

## 4. Probar sin datos reales

- Usa direcciones de correo controladas por ti y verifica la recepción de
  invitaciones, restablecimientos y avisos.
- Para pagos, usa solo credenciales y webhooks de prueba. Configúralos como
  variables de entorno si vas a probar el flujo Wompi.
- Verifica que una imagen de prueba de perfil sobreviva a un nuevo despliegue.
- No subas `voley.db`, exportaciones, respaldos ni archivos reales del club.
- Comprueba que login, restablecimiento e inscripción sigan disponibles sin
  iniciar sesión y que las fichas, documentos y fotos requieran autenticación.
- Instala la PWA y verifica que, sin conexión, solo aparezca la interfaz
  guardada; la aplicación no conserva respuestas de API ni datos privados.

## Límites y operación

- Render Free puede dormir después de un periodo sin tráfico y tardar en
  responder al primer acceso. El sistema de archivos local no es persistente;
  por eso los avatares se guardan en Supabase Storage.
- La base y los documentos usan la cuota gratuita de Supabase. Revisa las
  cuotas, política de pausa y opciones de recuperación vigentes antes de cada
  uso; no dependas de este piloto como respaldo.
- Los hashes bcrypt históricos se aceptan y se actualizan gradualmente al
  siguiente inicio de sesión correcto; no se restablecen contraseñas en masa.
  Los nuevos hashes usan SHA-256 antes de bcrypt para evitar el límite de 72
  bytes de bcrypt. Las sesiones existentes siguen válidas hasta un cambio o
  restablecimiento de contraseña.
- El login aplica demora progresiva y límite temporal por IP, sin desactivar
  cuentas. `FORWARDED_ALLOW_IPS` queda limitado por defecto a `127.0.0.1`.
  Si el proxy inmediato tiene una dirección fija, configura solo esa IP o red
  en `FORWARDED_ALLOW_IPS` y verifica que reemplace o agregue correctamente
  `X-Forwarded-For`; nunca uses `*` ni expongas el contenedor directamente a
  internet mientras confíe en esos encabezados. Si el proxy no está en la lista,
  el limitador verá la IP del proxy, por lo que configura la lista antes de
  habilitar el servicio para usuarios reales.
- Los coaches solo pueden modificar o borrar sesiones que tengan asignadas.
  El registro de horas debe coincidir con la fecha, categoría, hora de inicio y
  duración programadas en la sesión.
- La administración puede restringir accesos por número de documento. La ficha
  del deportista se conserva; la restricción impide crear accesos, desactiva la
  cuenta directa existente y desvincula esa ficha de los acudientes. Quitarla
  no reactiva cuentas ni restaura vínculos automáticamente.
- Los endpoints dinámicos no se guardan en caché, y el service worker solo
  almacena la lista explícita de archivos de interfaz. Login, inscripción y
  restablecimiento son públicos; las fichas, fotos y documentos no lo son.
- Mantén activa la privacidad del bucket y configura `APP_PUBLIC_URL` si usas
  un dominio propio. En producción, PostgreSQL exige TLS y la documentación
  interactiva de la API queda desactivada.
- No migres datos existentes al piloto. Si se decide salir de la prueba,
  realiza una migración y evaluación de privacidad por separado.
