# Transacciones Wompi heredadas

La app ya no permite iniciar pagos nuevos por Wompi. Las mensualidades, kits y accesorios se pagan únicamente por NEQUI o DAVIPLATA al número receptor configurable en **Pagos → Editar número receptor**, y el soporte se adjunta en la app para revisión administrativa. Consulta [pagos-electronicos.md](./pagos-electronicos.md) para el flujo vigente.

El endpoint firmado `/webhooks/wompi` se conserva solo para completar transacciones que hubieran quedado pendientes antes del cambio. Si hay una de estas transacciones, el servicio requiere las variables `WOMPI_PUBLIC_KEY`, `WOMPI_INTEGRITY_SECRET` y `WOMPI_EVENTS_SECRET` configuradas con llaves del mismo ambiente, además de la URL pública HTTPS `https://<dominio>/webhooks/wompi` registrada en Wompi.

No uses las llaves de Wompi para iniciar cobros nuevos. No las guardes en el frontend ni en el repositorio.
