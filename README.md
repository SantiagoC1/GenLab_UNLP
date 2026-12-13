# GenLab

Plataforma web para un laboratorio de genética que realiza **estudios de exoma clínico** para pacientes con sospecha de patologías lisosomales (enfermedad de Fabry, enfermedad de Pompe, mucopolisacaridosis tipo 1, enfermedad de Gaucher y ASMD). Incluye además un **chatbot para el paciente**, publicado como servicio independiente para que lo consuman otros grupos (módulo adicional 8).

Proyecto grupal de la materia Taller de Tecnologías de Producción de Software, Opción E (UNLP). El coloquio es el **martes 15 de diciembre de 2026**.

> **Estado (13/12/2026):** el flujo completo tiene lógica y tests, de la solicitud del médico al resultado: presupuesto, cobertura por obra social, pago particular con Mercado Pago y cuotas, cupones, turnos, muestra y remuestreo, logística con lotes y FedEx, bioinformática, historia clínica con permisos, auditoría, factura simulada de ARCA y tablero de gerencia. Qué se apartó de la especificación está en [`docs/Desvios.md`](docs/Desvios.md); el estado de los pendientes P1 a P17 y de los issues, en [`docs/Pendientes.md`](docs/Pendientes.md). Resultado de la última corrida: backend 2348 pruebas, chatbot 135, frontend 824 (820 pasan en Windows, los 4 restantes dependen del formato de fecha del sistema y pasan en el CI; ver [`docs/Checklist_release.md`](docs/Checklist_release.md)).

## Qué hace el sistema

Un estudio recorre estos estados, en este orden:

```mermaid
stateDiagram-v2
    [*] --> Creado
    Creado --> Pagado: pago particular
    Creado --> Autorizado: obra social autoriza
    Creado --> Rechazado: obra social rechaza
    Rechazado --> Autorizado: reautorización con demanda
    Pagado --> TurnoSacado
    Autorizado --> TurnoSacado
    TurnoSacado --> Pagado: cancelación
    TurnoSacado --> ListoParaRetirar: muestra notificada (cualquier volumen)
    TurnoSacado --> TurnoSacado: remuestreo
    ListoParaRetirar --> EnCaminoAlLaboratorioCentral: retira el transportista
    EnCaminoAlLaboratorioCentral --> EnLaboratorioCentral
    EnLaboratorioCentral --> EnViajeACorea: lote de 10 con permiso, retira FedEx
    EnViajeACorea --> EnElAreaDeBioinformatica: datos crudos cargados
    EnElAreaDeBioinformatica --> EnAnalisisPorUnBioinformatico
    EnAnalisisPorUnBioinformatico --> ResultadoDisponible
    EnAnalisisPorUnBioinformatico --> TurnoSacado: ADN insuficiente
    ResultadoDisponible --> [*]
```

Pompe urgente (paciente menor de 4 meses) no es un estado: es una marca de prioridad que adelanta el cierre del lote.

**Roles:** administrador general, gerente médico, médico tratante, paciente, administrativo del laboratorio, transportista y bioinformático.

## Stack

| Parte | Tecnología |
|---|---|
| Frontend | React, Vite, TypeScript, Tailwind, react-router, TanStack Query |
| Backend | FastAPI (Python 3.12) con Supabase (PostgreSQL y Auth) |
| Chatbot | Edge Function de Supabase (`supabase/functions/chat`), con modelos de IA gratuitos y respaldo por reglas. El FastAPI de `chatbot/` (versión 1.0) sigue en el repositorio, en `docker-compose.yml` y en CI |
| Local | docker-compose con backend, frontend y el FastAPI del chatbot heredado; la base es la de Supabase |
| Calidad | ruff y pytest (backend y chatbot), eslint, prettier y vitest (frontend) |
| CI | GitHub Actions: lint y tests de backend, chatbot (FastAPI) y frontend en cada PR; el frontend además compila. **`tablero-vue/` no está en el CI** |

## Empezar

**Requisitos:** Docker con Docker Compose, Git y, si querés usar los atajos, `make`. Para correr cosas fuera de Docker: Python 3.12 y Node 22.

```bash
git clone https://github.com/SantiagoC1/GenLab_UNLP.git
cd GenLab_UNLP
cp .env.example .env
make up
```

| Servicio | URL |
|---|---|
| Frontend | http://localhost:5173 |
| Backend (documentación de la API) | http://localhost:8000/docs |
| Chatbot (documentación de la API) | http://localhost:8001/docs |

Comandos útiles:

| Comando | Qué hace |
|---|---|
| `make up` / `make down` | Levanta o baja todos los servicios |
| `make test` | Corre los tests de backend, chatbot y frontend |
| `make lint` | Corre ruff, eslint y prettier |
| `make seed` | Carga los datos de ejemplo |

**En Windows** `make` no viene instalado. Instalalo con `winget install GnuWin32.Make`, usá WSL, o corré directamente los comandos de `docker compose` que figuran dentro del `Makefile`.

`make up` levanta el frontend en modo desarrollo: sirve para trabajar, pero muestra bajo cada título la referencia interna del escenario. **Para la demostración del coloquio se usa `npm run demo`** (versión de producción, puerto 5173), como explica la sección «Cómo correr la demo» de [`docs/Recorrido_demo.md`](docs/Recorrido_demo.md).

Antes de la primera ejecución, completá en `.env` lo que necesites. Las claves (por ejemplo las de los modelos de IA del chatbot) nunca se suben al repositorio.

### Instalación desde una máquina limpia

Con Docker (lo más simple):

1. Instalar Git, Docker con Docker Compose y, si querés los atajos, `make`.
2. `git clone <url del repositorio>` y `cd` a la carpeta.
3. `cp .env.example .env` y completar como mínimo `SUPABASE_URL`, `SUPABASE_KEY`, `SUPABASE_SERVICE_ROLE_KEY` y `SECRET_KEY` (32 caracteres o más; se genera con `python -c "import secrets; print(secrets.token_urlsafe(48))"`). Los valores de Supabase salen de *Project Settings > API* del proyecto; pedirlos al grupo, no están en el repositorio.
4. La base se arma a mano: pegar `supabase/schema.sql` completo en el SQL Editor de Supabase (se puede volver a ejecutar) y crear el primer administrador general con el SQL de la cabecera de ese archivo.
5. `make up` (o `docker compose up --build -d`).

Sin Docker: Python 3.12 y Node 22. Backend: `cd backend && python -m venv .venv`, activar el entorno, `pip install -e ".[dev]"` y `uvicorn app.main:app --reload --port 8000`. Frontend: `cd frontend && npm ci && npm run dev`. Chequeos: `pytest` y `ruff check .` en `backend/`; `npm run lint`, `npm run typecheck`, `npm test` y `npm run build` en `frontend/` (lo mismo que corre el CI).

### Variables de entorno

La lista completa, comentada y sin secretos, está en [`.env.example`](.env.example). Grupos: Supabase, sesión (`SECRET_KEY`, `SESSION_EXPIRE_MINUTES`, `MAX_FAILED_ATTEMPTS`, `CODE_EXPIRE_MINUTES`), `CORS_ORIGINS`, una `INTEGRACION_*` por módulo con sus URL y claves, Mercado Pago (`MERCADOPAGO_ACCESS_TOKEN`, **`MERCADOPAGO_USD_RATE` obligatoria con Mercado Pago real**, moneda, cuotas máximas), logística (`LOGISTICS_*`), `FRONTEND_URL`, `VITE_API_URL` y `SEED_*`. `DEV_AUTH` debe quedar en `false` fuera de la máquina de quien desarrolla.

### Workers

Dos procesos aparte, sin los cuales no hay recordatorios de turno ni ruta diaria del transportista:

| Worker | Comando | Qué hace |
|---|---|---|
| Recordatorios | `python -m scripts.reminder_worker` | Envía los recordatorios de turno que vencen |
| Logística | `python -m scripts.logistics_worker` | Genera la ruta diaria a la hora de `LOGISTICS_GENERATION_TIME` (09:00, hora de Buenos Aires) |

Se corren desde `backend/`, o juntos con `docker compose --profile workers up`. Más detalle en [`docs/Operacion_y_despliegue.md`](docs/Operacion_y_despliegue.md).

### Cómo correr la demo

El guion de 10 a 15 minutos y los comandos están en [`docs/Recorrido_demo.md`](docs/Recorrido_demo.md), sección «Cómo correr la demo». En resumen, en tres terminales desde la raíz: (1) cargar los datos con `python -m scripts.seed` dentro de `backend/`, (2) `uvicorn app.main:app --port 8000` en `backend/`, (3) `npm run demo` en `frontend/`.

**El seed lee las variables `SEED_*` del entorno de la terminal (`os.environ`), no del `.env`**: `scripts/seed.py` no carga ningún archivo `.env`. Fuera de Docker hay que definirlas en la terminal (en PowerShell, `$env:SEED_JOEL_EMAIL = "<mail>"`). Con `make seed`, el contenedor recibe el `.env` por `env_file` de `docker-compose.yml`, así que ahí sí podrían leerse; **a confirmar con el grupo** que ese camino funciona. Variables: `SEED_PASSWORD`, `SEED_ADMIN_EMAIL`, `SEED_JOEL_EMAIL`; `SEED_DOCTOR_EMAIL`; las opciones `--owner` y `--dry-run` ya están en `develop` (#149). Usá mails de placeholder en la documentación; los reales van solo en tu terminal.

### Ingresar con cada rol

La aplicación no tiene ningún selector de rol: cada persona ve solo el menú del rol con el que ingresa. Para recorrerla con otro rol hay que cerrar la sesión e ingresar con la cuenta de ese rol (las cuentas de la demostración las crea `make seed`; ver `docs/Recorrido_demo.md`).

El backend conserva `DEV_AUTH` (apagado por defecto): con `DEV_AUTH=true` acepta el encabezado `X-Dev-Role` en lugar del login, para probar la API con una herramienta como curl. **El frontend no lo usa ni manda ese encabezado.** Nunca activarlo fuera de la máquina de quien desarrolla.

## Tablero de BI

Además del tablero de gerencia de la plataforma (React, lee las tablas operativas por `/tablero`), hay un **tablero de BI** (#153) para el gerente médico y el administrador general. Los datos salen de un **data warehouse con modelo estrella** en el esquema `dw` de Supabase (`supabase/warehouse.sql`), que **se carga a mano** con `select dw.refresh();` (no hay worker ni cron). El backend lo expone en `GET /tablero-bi/*` (`backend/app/modules/tablero_bi/`, lee con la service role) y lo muestra `tablero-vue/`, una app Vue 3 aparte con login propio.

Para usarlo en local: ejecutar `supabase/warehouse.sql` en Supabase, agregar `dw` en Project Settings > API > Exposed schemas, correr `select dw.refresh();`, copiar `tablero-vue/.env.example` a `.env` y, en `tablero-vue/`, `npm ci && npm run dev` (http://localhost:5174). Si el `.env` del backend define `CORS_ORIGINS`, tiene que incluir `http://localhost:5174`. Qué falta (carga automática, CI, despliegue, comprobación con datos reales): D-15 en [`docs/Desvios.md`](docs/Desvios.md) y [`docs/Pendientes.md`](docs/Pendientes.md). Detalle para el coloquio: [`docs/estudio/12_tablero_bi.md`](docs/estudio/12_tablero_bi.md).

## Estructura del repositorio

```
frontend/                React. Una carpeta por rol en src/roles/
  src/roles/pantallas.ts     lista de pantallas por rol (el menú y las rutas salen de acá)
backend/
  app/core/                  configuración, seguridad, base de datos, errores y enums
  app/modules/               un paquete por área (ver la tabla de abajo)
  app/integrations/          un adaptador por módulo externo, con su simulador
  tests/
supabase/                SQL de las tablas: se ejecuta a mano, en orden, en el SQL Editor de Supabase
  warehouse.sql              esquema dw (modelo estrella) del tablero de BI; aparte de schema.sql
tablero-vue/             tablero de BI: app aparte en Vue 3 + Vite + ECharts (puerto 5174)
chatbot/                 servicio independiente, con su Dockerfile y sus tests
docs/                    especificación, reparto de tareas y escenarios
tools/                   issues.json y crear_issues.py
.github/                 CI, plantilla de PR y plantillas de issue
```

| Paquete de `modules/` | Cubre | Escenarios |
|---|---|---|
| `acceso` | Registro, alta, activación e ingreso | 1 a 4 |
| `config_medica` | Patologías lisosomales y síntomas | 5, 6 |
| `consulta_medica` | Pacientes y estudios | 7 a 10 |
| `presupuesto_pago` | Presupuesto, cobertura, pago y autorizaciones | 11 a 14, 18, 19 |
| `cupones` | Cupones de descuento | 15 a 17 |
| `turnos` | Turno, documentos, inasistencias, muestra y remuestreo | 20 a 25 |
| `logistica` | Orden del día, lotes, permiso y FedEx | 26 a 33 |
| `bioinformatica` | Datos crudos, análisis y resultados | 34 a 39 |
| `avisos` | Avisos dentro de la plataforma | 41 |

## Integraciones externas

Hay módulos que construyen otros grupos: Familiograma, SNOMED, Cupones, CDSS, Apigen, Obras sociales, Avisos, Optimización de recorrido y FedEx. A eso se suman la API del Ministerio de Salud y Mercado Pago. Cada uno tiene una interfaz, un simulador y, salvo dos excepciones, un cliente real en `backend/app/integrations/`.

La variable `INTEGRACION_<NOMBRE>` elige `simulador` o `real`. **Tienen cliente real implementado** Apigen, SNOMED, CDSS, Familiograma, Cupones, Obras sociales, Avisos, Optimización de recorrido, FedEx, Mercado Pago (ambiente de prueba) y el chatbot (`CHATBOT_INTEGRATION`). **Solo tienen simulador** el permiso del Ministerio de Salud y ARCA: con `real` no están implementados, porque no hay un servicio con el que conectarse (ARCA necesita CUIT y certificado de homologación). El detalle por módulo (credenciales, límites y cómo activarlo) está en la tabla de [`docs/Operacion_y_despliegue.md`](docs/Operacion_y_despliegue.md). Los clientes reales se probaron con HTTP simulado; ninguno se probó en vivo contra el servicio de otro grupo (a confirmar con el grupo).

**Valores por defecto.** En el código (`backend/app/core/config.py`) todas las integraciones arrancan en `simulador`. La plantilla `.env.example` repite eso, con **una excepción: `INTEGRACION_FEDEX=real`**. `real` programa un retiro real en FedEx y requiere credenciales; FedEx solo opera en modo real y por consulta, y con `simulador` la pantalla de retiro responde 503 `fedex_real_integration_required` (desvío D-3 de `docs/Desvios.md`).

## Chatbot

Servicio independiente, pensado para que otros grupos lo consuman. **El vigente es la Edge Function de Supabase** en `supabase/functions/chat` (versión 2.0 del contrato). Se consulta por HTTPS con `apikey` y `x-chatbot-token`; el contrato y los ejemplos están en [`docs/Contrato_API_Chatbot.md`](docs/Contrato_API_Chatbot.md), [`docs/Guia_consumo_chatbot.md`](docs/Guia_consumo_chatbot.md) y [`docs/chatbot.http`](docs/chatbot.http). Nuestro backend reenvía las consultas del paciente con `CHATBOT_INTEGRATION=real`; con `simulador` (por defecto) responde con datos de ejemplo.

El FastAPI de `chatbot/` (versión 1.0, puerto 8001, `X-API-Key`) **sigue en el repositorio**, en `docker-compose.yml` y en CI, pero ya no es el contrato vigente. Su documentación está en [`chatbot/README.md`](chatbot/README.md).

## Cómo trabajamos

- Las tareas están en los issues, numeradas como `[3.3]` o `[CB2]`. Cada una tiene sus criterios de aceptación.
- Ramas `feature/<id-tarea>-descripcion` creadas desde `develop`.
- Todo cambio entra por pull request, con al menos una revisión. Nadie hace push directo a `main` ni a `develop`.
- Usamos el vocabulario del glosario LEL en pantallas, mails y documentos.

Los detalles están en [`CONTRIBUTING.md`](CONTRIBUTING.md).

## Documentación

- [Especificación de requerimientos](docs/Especificacion_requerimientos_GenLab.md): alcance, módulos y requerimientos.
- [Reparto de tareas](docs/Reparto_de_tareas_GenLab.md): quién hace qué y en qué orden.
- [Escenarios de Leite](docs/Escenarios_laboratorio_genetica_v3.md): los 41 escenarios del dominio.
- [Desvíos](docs/Desvios.md), [Matriz de trazabilidad](docs/Matriz_trazabilidad.md), [Casos de prueba](docs/Casos_de_prueba_B.md) y [Pendientes e issues](docs/Pendientes.md).
- [Operación y despliegue](docs/Operacion_y_despliegue.md) y [Checklist de release](docs/Checklist_release.md); [código muerto](docs/Codigo_muerto.md) y [CHANGELOG](CHANGELOG.md).
- [Guía de estudio para el coloquio](docs/estudio/): un archivo por tema.

## Decisiones tomadas para el esqueleto (histórico)

<details>
<summary>Ver las decisiones</summary>

Donde la consigna era ambigua, se eligió la opción más simple:

- **Pantallas del frontend.** La especificación no incluye una lista de pantallas. Se derivaron de los módulos M1 a M11 y de los 41 escenarios, y cada pantalla indica su escenario y sus requerimientos. Si cambia el reparto, se edita `frontend/src/roles/pantallas.ts` y el archivo de la pantalla.
- **Pantallas públicas.** Registrarse e Ingresar no pertenecen a un rol y viven en `src/roles/publico/`.
- **Avisos.** Es una sola pantalla (`/avisos`) y aparece en el menú de todos los roles.
- **Rol.** El rol sale de la sesión que abre el ingreso (se guarda en `sessionStorage`, solo en la pestaña). No hay selector de rol.
- **Tests de humo.** Cada paquete de `modules/` expone `GET /<modulo>/ping` solo para probar que el router está registrado. Se borra cuando el paquete tenga endpoints reales.
- **Estados.** `EstadoEstudio` usa valores sin espacios (`TurnoSacado`, `EnViajeACorea`). Pompe urgente es un booleano aparte.
- **Chatbot.** `CHATBOT_AVAILABLE=false` lo apaga. Si fallan los modelos de lenguaje, el chatbot sigue respondiendo con reglas y `/health` no lo refleja.
- **Ruff.** Se desactivó la regla E501 (largo de línea). El formateador se ocupa del código.
- **Hash y sesiones.** `core/security.py` solo declara el contrato (`requiere_rol`). Lo implementa la tarea 1.4.

</details>

## Equipo

| Integrante | Foco |
|---|---|
| Integrante A | Núcleo, acceso, consulta médica y contenido del chatbot |
| Integrante B | Presupuesto, pago, cupones, turnos y servicio del chatbot |
| Integrante C | Logística, bioinformática, avisos e interfaz del chatbot |