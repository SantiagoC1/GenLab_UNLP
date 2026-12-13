# CHANGELOG

Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/). Las referencias `#n` son pull requests del repositorio. Se armó el 12/12/2026 a partir del historial de `develop` hasta `827cc9a` (merge del #153); `main` solo tiene el commit de la cátedra (`a51af7a`).

## [1.0.0] - propuesta (pendiente de decisión del grupo, ver `docs/Checklist_release.md`)

Primera entrega: todo lo de `develop` llega a `main`.

### Agregado
- **Acceso y usuarios:** registro, alta por el administrador general, aprobación de autoaltas, ingreso con código por mail y dispositivos de confianza, bloqueo a 5 intentos (#54, #56, #57, #127).
- **Consulta médica:** alta de pacientes y estudios, SNOMED, CDSS, Apigen y familiograma (#78, #83, #84, #85); regla de sospecha en el familiograma con un checkbox (#147).
- **Presupuesto, cobertura y pago:** presupuesto, obras sociales con cliente real, pago particular, **Mercado Pago con cuotas** y botón "Ya pagué, consultar mi pago" (#55, #60, #79, #98, #102, #108, #109).
- **Cupones:** generar, asignar y aplicar, con cliente real (#107); el módulo externo recibe siempre un gerente fijo con `CUPONES_GERENTE_ID` (#147).
- **Turnos y muestras:** turnos con persistencia, recordatorios, muestra, remuestreo pedido por el administrativo sin umbral de 2 ml (#95, #105).
- **Logística y bioinformática:** ruta diaria, lotes de 10 con cierre por Pompe urgente, permiso del Ministerio simulado, retiro con FedEx por consulta, datos crudos, análisis, informe y reanálisis (#134, #129).
- **Historia clínica con permisos y auditoría** de cambios de pacientes, familiares, estudios y lotes (#136, #137, #147).
- **Facturación:** comprobante simulado de ARCA (#146).
- **Tablero de gerencia** operativo, con API `GET /tablero/...` que lee las tablas operativas y gráficos SVG en React (#129, #132).
- **Tablero de BI (#153):** data warehouse con modelo estrella en el esquema `dw` de Supabase (`supabase/warehouse.sql`, aparte de `schema.sql`, que se carga a mano con `select dw.refresh();`), API `GET /tablero-bi/...` solo para el gerente médico y el administrador general (`backend/app/modules/tablero_bi/`) y una app aparte, `tablero-vue/` (Vue 3, Vite y ECharts, puerto 5174, con login propio, tema claro y oscuro y drill down de año a mes y día).
- **Interfaz:** paleta de marca, tema oscuro, componentes compartidos, pantalla de inicio por rol y rediseño de turnos (#99, #110, #111, #138, #140, #142, #143, #144).
- **Operación:** `docker-compose` con perfil de workers, `render.yaml`, `backend/Dockerfile.prod`, `frontend/vercel.json`, datos de demostración (`make seed`) y guion de la demo (#106, #123).
- **Documentación y despliegue:** especificación, desvíos, matriz de trazabilidad, casos de prueba, operación y despliegue, pendientes, guía de estudio para el coloquio (`docs/estudio/`), checklist de release, `render.yaml`, `backend/Dockerfile.prod` y `frontend/vercel.json` (#148).
- **Datos de demostración:** el seed acepta `--owner` (una copia de datos por integrante), `--dry-run` y `--retime`, y toma la cuenta de Joel y de su médico de `SEED_JOEL_EMAIL` y `SEED_DOCTOR_EMAIL` (#149).
- **Datos crudos de bioinformática:** la descarga conserva el nombre y la extensión originales del archivo (#151).

### Cambiado
- `POST /acceso/login` acepta el campo opcional `allowed_roles`: si el rol de la cuenta no figura, responde 403 después de validar la contraseña y antes de mandar el código por mail. La plataforma React no lo envía y no cambia (#153).
- `CORS_ORIGINS` tiene por defecto en el código `http://localhost:5173,http://localhost:5174` (#153); la plantilla `.env.example` sigue con una sola.
- El selector de rol del frontend se eliminó: cada persona ve el menú de su rol (#117).
- El pago simulado se rechaza cuando Mercado Pago es real (#119).
- Los módulos externos caídos se muestran en palabras simples y no se reintentan (#113).
- `MERCADOPAGO_USD_RATE` es obligatoria con Mercado Pago real.
- Se corrigieron errores de lint y tests intermitentes del frontend (#97, #104).

### Corregido
- Los estudios Pompe urgente van primero en los documentos para el Ministerio de Salud (#152).
- Correcciones de la auditoría de los 43 escenarios (#145).
- Falta de `tzdata` en las dependencias del backend (#135).

### Conocido / sin resolver
- FedEx solo opera en modo real y por consulta (D-3).
- ARCA y el Ministerio de Salud no tienen cliente real.
- Sin estado por cuota; sin webhooks de Mercado Pago.
- Credenciales de FedEx viejas en el historial de git (commit `c91c2bf`): rotarlas.
- Tablero de BI: el warehouse se actualiza a mano (no hay worker ni cron), `supabase/warehouse.sql` no está en `schema.sql`, `tablero-vue/` no está en el CI ni tiene configuración de despliegue, y nada se comprobó contra datos reales (D-15 y `docs/Pendientes.md`).
- Ver `docs/Desvios.md` y `docs/Pendientes.md`.

### Pruebas (corrida sobre `827cc9a`, 13/12/2026)
- Backend 2348 de 2348; chatbot 135 de 135; frontend 824 (820 pasan, las 4 que fallan son de `carrier/` por el formato de fecha de Windows y pasan en el CI); `tablero-vue/` 19 de 19 con `vue-tsc`, Prettier y `vite build` sin errores. El CI de `develop` está en verde en `827cc9a`.

## [Sin versionar] - hasta la entrega

- `main`: `a51af7a`, documentación de la cátedra y herramientas de carga de issues.
- `develop`: 70 merges de primer padre acumulados desde `chore/esqueleto` (#54).

## Propuesta de tag y release

- Tag anotado **`v1.0.0`** sobre el commit de merge a `main` (no antes de que el grupo cierre la checklist de `docs/Checklist_release.md`).
- Título de la release: "GenLab 1.0.0, entrega del coloquio". Cuerpo: esta sección, con el enlace a `docs/Desvios.md`.
- Comandos (los corre el grupo, no se ejecutaron): `git tag -a v1.0.0 -m "GenLab 1.0.0" <commit>` y luego `git push origin v1.0.0`, y crear la release en GitHub.
- Alternativa más prudente: `v1.0.0-rc.1` hasta ejecutar los casos de prueba manuales (hoy sin resultado registrado).
