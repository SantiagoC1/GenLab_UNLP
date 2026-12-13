# Despliegue de GenLab

Arquitectura recomendada:

| Parte | Dónde | Por qué |
|---|---|---|
| Frontend (React + Vite) | Vercel | Es estático, Vercel lo sirve sin esfuerzo |
| Backend (FastAPI) | Render (Docker) | Proceso permanente, no serverless |
| Workers (recordatorios, logística) | Render, como workers | Son procesos de larga duración |
| Base de datos | Supabase | Ya está en la nube |
| Tablero de BI (Vue + Vite) | Vercel, como proyecto aparte (propuesta: no hay configuración en el repo) | Es estático, como el frontend |
| Chatbot | Edge Function de Supabase | El backend lo consume con `CHATBOT_URL` |

Archivos que se agregaron para esto: `frontend/vercel.json`, `backend/Dockerfile.prod` y `render.yaml`. **`tablero-vue/` no tiene `vercel.json` ni entrada en `render.yaml`.**

## 1. Backend en Render

1. En Render: **New > Blueprint** y elegir el repo. Toma `render.yaml` de la raíz.
2. Completar las variables marcadas como secretas. Se copian de `backend/.env`:
   `SUPABASE_URL`, `SUPABASE_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `MERCADOPAGO_ACCESS_TOKEN`,
   `MERCADOPAGO_USD_RATE`, y las `INTEGRACION_*` con sus `*_URL` y `*_APIKEY`.
3. `DEV_AUTH` tiene que quedar en `false`.
4. Cuando Vercel te dé la URL del frontend, volver y cargar `CORS_ORIGINS` y `FRONTEND_URL` con esa URL
   (sin barra final). Sin `CORS_ORIGINS` el navegador bloquea todas las llamadas.
5. Probar `https://<tu-backend>.onrender.com/health`: tiene que devolver `{"estado":"ok"}`.

Si el backend usa `MERCADOPAGO_USD_RATE` con `INTEGRACION_MERCADOPAGO=real`, es obligatorio definirla
(si falta, el backend no arranca, es lo esperado).

## 2. Frontend en Vercel

1. En Vercel: **Add New > Project**, importar el repo.
2. **Root Directory**: `frontend`. El resto lo toma de `vercel.json`.
3. Variables de entorno:
   - `VITE_API_URL` = URL pública del backend (por ejemplo `https://genlab-backend.onrender.com`)
   - `VITE_DEV_AUTH` = `false`
4. Deploy. El `rewrite` de `vercel.json` hace que rutas como `/ingresar` no den 404 al recargar.

`VITE_*` se incrusta al compilar: si cambiás la URL del backend hay que volver a desplegar el frontend.

## 3. Mercado Pago

Con el backend y el frontend en https público:

- `FRONTEND_URL` debe ser la URL de Vercel, así Mercado Pago ya puede usar `back_urls` y `auto_return`.
- El botón "Ya pagué, consultar mi pago" sigue funcionando como respaldo.

## 4. Workers

`reminder_worker` y `logistics_worker` son procesos que no terminan, no pueden correr en Vercel.
En `render.yaml` están comentados porque los workers de Render son un tipo de instancia pago.
Si no hacen falta para la demo, se dejan apagados. Si no, se descomentan o se corren desde una máquina
propia con `docker compose --profile workers up`.

## 5. Avisos

- Render en plan gratis duerme el servicio tras un rato sin tráfico. La primera consulta tarda en responder.
  Conviene despertarlo antes de una demo o del video.
- Antes de hacer público el repo o desplegar, revisar que `.env.example` y el historial de git no
  tengan credenciales (hay credenciales de FedEx viejas en el historial, ver checklist sección 7).

## 6. Tablero de BI (warehouse y `tablero-vue`)

El tablero de BI (#153) necesita tres cosas que no están en los pasos anteriores. Ninguna cambia una integración de real a simulador.

1. **Crear el warehouse.** En el SQL Editor de Supabase, ejecutar `supabase/warehouse.sql` **después** de `schema.sql` (se puede repetir). Es un archivo aparte: `schema.sql` no lo incluye.
2. **Exponer el schema.** Project Settings > API > **Exposed schemas**: agregar `dw`. Sin esto el backend no puede leerlo y `/tablero-bi/*` falla.
3. **Cargarlo.** Ejecutar `select dw.refresh();` y comprobar `select * from dw.load_log order by id desc limit 1;`. Hay que repetirlo cada vez que se quieran números nuevos (por ejemplo antes de la demostración): no hay worker ni cron.
4. **Desplegar `tablero-vue/`** (propuesta, no probada): en Vercel, **Add New > Project**, mismo repo, **Root Directory** `tablero-vue`, framework Vite, `npm ci` y `npm run build` (ejecuta `vue-tsc --noEmit && vite build`), salida `dist`. Variable `VITE_API_URL` = URL pública del backend. Es una sola pantalla sin rutas, así que no necesita `rewrites`. Como `VITE_*` se incrusta al compilar, si cambia la URL del backend hay que volver a desplegar.
5. **CORS.** En Render, sumar la URL pública del tablero a `CORS_ORIGINS`, separada por coma de la del frontend y sin barra final (por ejemplo `https://frontend.vercel.app,https://tablero.vercel.app`). El valor por defecto del código ya incluye `http://localhost:5174`, pero `render.yaml` y `.env.example` definen `CORS_ORIGINS` y lo pisan.

El tablero lo pueden abrir el gerente médico y el administrador general: otro rol recibe 403 al ingresar.
