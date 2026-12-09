# Sesión vencida y falta de conexión

Cómo se comporta el frontend ante dos situaciones que valen para todas las pantallas.

## El servidor no responde

- Si una petición falla sin recibir respuesta (error de red), se consulta `GET /health`. Solo si también falla, se muestra arriba de la pantalla el aviso "No pudimos conectar con el servidor. Reintentando…" con el botón "Reintentar".
- Hay un único aviso y un único sondeo aunque fallen varias peticiones a la vez. Mientras el servidor está caído se consulta `/health` cada 12 segundos. Al volver, el aviso se reemplaza unos segundos por "Conexión restablecida" y se oculta.
- Una petición que supera los 60 segundos se corta, pero eso no marca el servidor como caído: la pantalla muestra su propio error, como siempre. Lo mismo vale para cualquier otro fallo (4xx, 5xx): cada pantalla mantiene su texto.
- El aviso está montado una sola vez en `App.tsx`, por lo que se ve en pantallas públicas y autenticadas. La lógica está en `lib/connection.ts` y la pieza visual en `components/ConnectionBanner.tsx`.

## La sesión venció

- Solo un 401 con `code = invalid_session` en una petición hecha con sesión la cierra. Un 401 sin ese código (credenciales o código de verificación incorrectos) no cierra nada, y un 403 muestra el mensaje de permisos y conserva la sesión.
- Al vencer, se limpia la sesión y se lleva a `/ingresar` con el mensaje "Tu sesión venció. Volvé a ingresar.". Después de ingresar se vuelve a la pantalla donde estaba, si pertenece al rol con el que se ingresó; si no, a la pantalla inicial del rol.
- Si varias peticiones paralelas reciben el 401, la expiración se atiende una sola vez (`markSessionExpired` en `lib/session.ts`); la marca se reinicia al guardar una sesión nueva.
- Las descargas de `lib/download.ts` tienen el mismo manejo. Las pantallas que llaman a `fetch` directamente no pasan por él: deben usar `request` de `lib/api.ts` (o `downloadFile`).
