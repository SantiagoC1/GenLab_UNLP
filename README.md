# GenLab

Plataforma web para un laboratorio de genética que realiza **estudios de exoma clínico** para pacientes con sospecha de patologías lisosomales (enfermedad de Fabry, enfermedad de Pompe, mucopolisacaridosis tipo 1, enfermedad de Gaucher y ASMD). Incluye además un **chatbot para el paciente**, publicado como servicio independiente para que lo consuman otros grupos (módulo adicional 8).

Proyecto grupal de la materia Taller de Tecnologías de Producción de Software, Opción E (UNLP). El coloquio es el **7 de diciembre de 2026**.

> **Estado:** el flujo de presupuesto, cobertura, pago, cupones, turnos, muestras y remuestreo tiene lógica y tests (ver `docs/Casos_de_prueba_B.md`). Lo que no está implementado de esa parte (cuotas con estado por cuota, factura con ARCA, historia clínica con permisos, auditoría) figura en `docs/Recorrido_demo.md` (sección 7). El resto de los módulos y las tareas pendientes están en los [issues](../../issues).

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
| CI | GitHub Actions: lint y tests de backend, chatbot (FastAPI) y frontend en cada PR; el frontend además compila |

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

### Ingresar con cada rol

La aplicación no tiene ningún selector de rol: cada persona ve solo el menú del rol con el que ingresa. Para recorrerla con otro rol hay que cerrar la sesión e ingresar con la cuenta de ese rol (las cuentas de la demostración las crea `make seed`; ver `docs/Recorrido_demo.md`).

El backend conserva `DEV_AUTH` (apagado por defecto): con `DEV_AUTH=true` acepta el encabezado `X-Dev-Role` en lugar del login, para probar la API con una herramienta como curl. **El frontend no lo usa ni manda ese encabezado.** Nunca activarlo fuera de la máquina de quien desarrolla.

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

Hay módulos que construyen otros grupos: Familiograma, SNOMED, Cupones, CDSS, Apigen, Obras sociales, Avisos, Optimización de recorrido y FedEx. A eso se suman la API del Ministerio de Salud y Mercado Pago. Cada uno tiene una interfaz y un simulador en `backend/app/integrations/`, así que se puede desarrollar sin depender de nadie.

La variable `INTEGRACION_<NOMBRE>` elige `simulador` (por defecto) o `real`. Tienen cliente real Familiograma, SNOMED, Cupones, CDSS, Obras sociales y Mercado Pago (ambiente de prueba); Apigen lo tiene de forma parcial (los métodos de variantes y diagnóstico lanzan `NotImplementedError`). Avisos, Optimización de recorrido, FedEx y Ministerio de Salud solo tienen simulador: con `real` lanzan `NotImplementedError`. El chatbot se elige con `CHATBOT_INTEGRATION`. Las variables de cada módulo están en `.env.example`.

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