# Correos de restablecimiento y pagos

La aplicación envía una contraseña temporal al correo registrado cuando se solicita un restablecimiento. Esta vence en 30 minutos, solo permite completar el cambio de contraseña y se almacena en la base de datos como hash. Para usarla, vuelve a **Olvidé mi contraseña** e ingresa el correo, la contraseña temporal y una contraseña nueva. No se requiere un dominio ni abrir un enlace. Cuando se aprueba un pago automático de Wompi o una solicitud revisada por administración, se envía una notificación al alumno/acudiente y una alerta a la dirección administradora.

## Configuración recomendada para Render: Brevo por HTTPS

Render bloquea las conexiones SMTP salientes. Configura en el Dashboard de
Render, o mediante el asistente de `render.yaml`:

- `EMAIL_PROVIDER=brevo`
- `BREVO_API_KEY`: clave de API de Brevo; mantenla solo como secreto en Render.
- `BREVO_SENDER_EMAIL`: dirección verificada en Brevo.
- `BREVO_SENDER_NAME=FVC Volleyball Club Noeud Sportif`
- `PAYMENT_ALERT_EMAIL=fvcvoley@gmail.com`

Verifica el remitente en Brevo antes de enviar correos. El servicio usa la API
transaccional por HTTPS, no SMTP; no hace falta guardar una contraseña de
aplicación de Gmail. Render proporciona la URL pública mediante
`RENDER_EXTERNAL_URL`; para un dominio propio se puede definir
`APP_PUBLIC_URL`.

## SMTP para desarrollo local

Para mantener el envío local con Gmail configura `EMAIL_PROVIDER=smtp`,
`SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=587`, `SMTP_USER`,
`SMTP_PASSWORD` (contraseña de aplicación, no la contraseña habitual) y
`SMTP_FROM`. Guarda estos valores en `.env`, nunca en Git. En producción con
Render no uses este modo: sus puertos SMTP salientes están bloqueados.

La configuración del piloto Render + Supabase + Brevo está en
[despliegue del piloto gratuito](./despliegue-render-supabase-piloto.md).

## Inscripción pública de deportistas

La aplicación ofrece el formulario público en `/inscribirme`. Al completar una
inscripción, crea la ficha, una cuenta de deportista y una de acudiente, las
vincula y envía a cada correo un usuario y una clave temporal de un solo uso.
La clave vence en 30 minutos y se usa en **Olvidé mi contraseña** para establecer
una contraseña personal antes de iniciar sesión. Si el acudiente ya tiene una
cuenta activa, se vincula el nuevo deportista y se le envía una notificación sin
cambiar su contraseña.

La importación de Excel usa el mismo proceso. La plantilla incluye `Correo
deportista` y `Correo acudiente`; son obligatorios y deben ser distintos. Un
correo de acudiente existente se reutiliza para vincular hermanos a la misma
cuenta, sin restablecer sus credenciales. Los correos SMTP fallidos se reportan
por fila; las cuentas permanecen creadas y se puede solicitar otra clave desde
la pantalla de acceso.

Para integrar Wix u otro formulario externo, configura el servicio externo para
enviar `POST application/json` a:

`https://TU-DOMINIO/inscripciones/webhook`

Campos aceptados:

- `nombre_completo` o `name` + `apellido`
- `documento` o `numero_de_documento`
- `email` o `correo`
- `email_acudiente` o `correo_acudiente`
- `fecha_nacimiento`
- `sexo` (`Masculino`/`Femenino`, `Masc`/`Fem`)
- `telefono` o `telefono_contacto`
- `nombre_acudiente`
- `telefono_acudiente`

Para proteger la llamada desde un webhook, agrega también al `.env`:

```env
INSCRIPCION_WEBHOOK_SECRET=valor-largo-aleatorio
APP_PUBLIC_URL=https://TU-DOMINIO
```

Luego Wix u el proveedor debe enviar el encabezado
`X-Inscripcion-Token: valor-largo-aleatorio`. Si no se configura
`INSCRIPCION_WEBHOOK_SECRET`, la ruta pública acepta solicitudes sin
encabezado; por eso se recomienda mantener el secreto en producción.

Si un correo de pago no se puede entregar, el pago permanece registrado; el resultado de la operación y el log del servidor indican que falló la notificación. El restablecimiento informa cuando el servicio de correo no está configurado o no puede enviar el mensaje.

## SMTP rechaza la IP

Si el log muestra `Brevo rechazó el correo`, verifica que la clave de API sea
válida y que `BREVO_SENDER_EMAIL` coincida con un remitente verificado. El
mensaje de error no incluye la clave ni el cuerpo de respuesta del proveedor.
