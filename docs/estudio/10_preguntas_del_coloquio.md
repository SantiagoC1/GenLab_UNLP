# 10. Preguntas del coloquio

## En 1 minuto

Hay 56 preguntas con respuesta modelo, agrupadas por tema. Las respuestas salen de lo verificado en los archivos 01 a 09 de esta carpeta y citan la ruta donde se comprueba. Donde algo no está confirmado, la respuesta lo dice. Conviene leerlas en voz alta y adaptarlas a las propias palabras: no memorizarlas.

---

## A. Requerimientos

**1. ¿Qué problema resuelve GenLab?**
Gestiona el recorrido completo de un estudio de exoma clínico para pacientes con sospecha de patologías lisosomales (Fabry, Pompe, MPS I, Gaucher y ASMD), desde que el médico lo solicita hasta que el bioinformático emite el resultado. Cubre presupuesto, cobertura o pago, turno, muestra, logística a Corea y análisis. Está en `README.md` y `docs/Especificacion_requerimientos_GenLab.md`.

**2. ¿De dónde salieron los requerimientos?**
De la entrevista al Product Owner, de los escenarios v3 (`docs/Escenarios_laboratorio_genetica_v3.md`) y del PDF de módulos adicionales. La especificación marca lo que viene del PDF, lo que es supuesto nuestro y lo que el PO pidió sujeto a costo (nota de procedencia, `docs/Especificacion_requerimientos_GenLab.md:5-11`).

**3. ¿Qué roles tiene el sistema?**
Siete: administrador general, gerente médico, médico tratante, paciente, administrativo del laboratorio, transportista y bioinformático (`backend/app/core/enums.py`, clase `Rol`). Cada uno ve solo su menú (`frontend/src/roles/pantallas.ts`).

**4. ¿Qué es Pompe urgente y cómo se modela?**
Es un paciente menor de 4 meses con sospecha de Pompe. No es un estado sino una marca de prioridad (`studies.pompe_urgent`) que cierra el lote en curso en cuanto llega ese estudio (`backend/app/modules/consulta_medica/service.py:228`; `supabase/schema.sql:2361`).

**5. ¿Qué requerimientos se desviaron de lo especificado?**
El principal es el mapa de laboratorios, reemplazado por tarjetas con filtro (D-1 en `docs/AUDITORIA_ESCENARIOS.md:203`). También las cuotas, que maneja Mercado Pago sin estado por cuota, y el familiograma, que devuelve SVG y no PDF. El documento de desvíos con motivo y estado se entrega en la etapa de release.

**6. ¿Qué no se llegó a implementar?**
ARCA real, Ministerio de Salud real, estado por cuota y la prueba de los módulos de otros grupos contra servicios vivos. ARCA y el Ministerio son simulados a propósito (`docs/ARCA_SIMULADO.md`, `Especificacion_requerimientos_GenLab.md:34`).

## B. Arquitectura

**7. ¿Cómo está organizado el sistema?**
Frontend React, backend FastAPI y base Postgres en Supabase. El backend se divide en módulos por área, y cada módulo en router, servicio y repositorio. Los sistemas externos entran por adaptadores (`docs/estudio/02_arquitectura.md`).

**8. ¿Por qué un monolito modular y no microservicios?**
El repo no deja escrito un motivo formal. Lo que se ve es un único backend con 15 routers (`backend/app/main.py`), con un solo despliegue y un equipo chico. A confirmar con el grupo cómo se justifica; una respuesta razonable es que la complejidad de varios servicios no se justifica por el tamaño.

**9. ¿Para qué sirve la capa de repositorio?**
Separa las reglas de cómo se guardan los datos. Hay una implementación en Supabase y otra en memoria para tests, ambas detrás de la misma interfaz (`backend/app/modules/presupuesto_pago/repositorio.py:100`). El servicio no sabe cuál usa.

**10. ¿Qué es un adaptador de integración?**
Una clase con el contrato de un módulo externo, con un simulador y un cliente real. `obtener_<modulo>()` elige según `INTEGRACION_<MODULO>` (`backend/app/integrations/`, `core/config.py`). Permite desarrollar sin depender de otros grupos.

**11. ¿Cómo se garantiza que un cambio de estado no quede a medias?**
Con funciones SQL (RPC) que validan la transición, actualizan el estudio y escriben el historial en una sola transacción: `change_study_state_atomic` (`supabase/schema.sql:1586`). Las operaciones de logística se serializan con un lock asesor.

**12. ¿Qué hacen los workers y por qué no corren en Vercel?**
`reminder_worker` envía los recordatorios de turno y `logistics_worker` genera la ruta diaria. Son procesos que no terminan, y Vercel solo sirve el frontend estático (`docs/Despliegue.md`, sección 4; `backend/scripts/`).

## C. Backend

**13. ¿Cómo se protege un endpoint por rol?**
Con `Depends(require_role(Rol.X))`, que devuelve 403 si el rol no coincide (`backend/app/core/security.py:118`). Ejemplo: `presupuesto_pago/router.py:56`.

**14. ¿Cómo funciona la sesión?**
El login devuelve un token HS256 firmado con `SECRET_KEY` (mínimo 32 caracteres) que dura 30 minutos por defecto. El frontend lo manda como `Bearer` y el backend lo decodifica en `get_session_user` (`core/security.py:36,78`).

**15. ¿Cómo se manejan los errores de negocio?**
Con excepciones que heredan de `BusinessRuleError`, con código HTTP y un `code` opcional. Un handler las convierte en `{"detalle": ..., "code": ...}` (`core/errors.py`). El frontend lee `detalle` y muestra el mensaje (`frontend/src/lib/api.ts:60`).

**16. ¿Qué pasa si un módulo externo no responde?**
Se lanza `InvalidIntegration` (503) y el mensaje indica el módulo. Lo ya cargado no se pierde (M10-RF3). En el frontend se traduce a un texto claro con `errorMessage` (`api.ts:131`). No se reintenta ante 503.

**17. ¿Cómo se configura por entorno?**
Con variables de entorno leídas por `Settings` de `pydantic-settings` (`core/config.py`). Cada integración tiene su `INTEGRACION_*`. Con Mercado Pago real, `MERCADOPAGO_USD_RATE` es obligatorio: sin ella el backend no arranca (`config.py:86`).

**18. ¿Qué es `DEV_AUTH`?**
Un bypass solo de desarrollo: acepta `X-Dev-Role` en lugar del login. Debe estar en `false` fuera de la máquina del desarrollador. Avisa por log cuando está activo (`core/dev_auth.py`). El frontend no lo usa.

## D. Frontend

**19. ¿Qué es un componente y qué es una prop?**
Un componente es una función que devuelve interfaz; una prop es un dato que recibe. Ejemplo: `Button` recibe `variant` y `loading` (`frontend/src/components/Button.tsx:3-8`).

**20. ¿Cómo se manejan los datos que vienen del backend?**
Con TanStack Query: `useQuery` para leer (`AltaUsuarioPantalla.tsx:54`) y `useMutation` para acciones (`IngresarPantalla.tsx:40`). Guarda en caché y expone estado de carga y error.

**21. ¿Cómo se protegen las rutas por rol en el frontend?**
Con `ProtectedRoute` y un filtro que registra solo las pantallas del rol de la sesión (`App.tsx:17-45`). Es una comodidad: la seguridad real está en el backend.

**22. ¿Cómo funciona el tema claro y oscuro?**
La preferencia se guarda en `localStorage` y `index.html` la aplica antes del primer dibujo. El CSS define los mismos tokens con valores distintos bajo `data-theme="dark"` (`lib/theme.ts`, `index.css:160`).

**23. ¿Qué cambia en Tailwind v4?**
Los valores se definen en el CSS con `@theme` y no en un archivo de configuración JavaScript. Usamos nombres de token como `bg-brand-solid` y nunca colores sueltos (`index.css:4,25`).

**24. ¿Cómo se prueba el frontend?**
Con Vitest y Testing Library, en entorno jsdom (`vite.config.ts:9-13`). Los tests renderizan componentes y buscan elementos por rol y texto, por ejemplo `ThemeToggle.test.tsx`. No hay pruebas de navegador de punta a punta.

## E. Base de datos

**25. ¿Por qué RLS activada sin políticas?**
Porque el backend usa la service role, que no pasa por RLS, y se quiere que la clave pública no pueda leer nada. Los permisos de `anon` y `authenticated` se quitan en `supabase/schema.sql:578-617`.

**26. ¿Cómo funciona el login por código?**
Si el dispositivo no es de confianza, Supabase envía un código por mail y el backend devuelve un `challenge` firmado. Con el código correcto se crea la sesión y se guarda el dispositivo como de confianza (hash SHA-256, nunca el identificador) (`acceso/service.py:195-260`).

**27. ¿Qué pasa tras cinco intentos fallidos?**
La cuenta queda bloqueada y responde 423. La desbloquea el administrador general o un SQL manual (`acceso/service.py:174-186`, `acceso/router.py`).

**28. ¿Cómo se audita?**
Los servicios llaman a `record_audit` y se escribe en `audit_log` con usuario, acción y detalle (`auditoria/service.py:8`). Los cambios de estado quedan en `study_state_history`. No se usan triggers porque la service role no identifica al usuario.

**29. ¿Cómo se garantiza el lote de 10?**
Con la regla dentro de `register_route_delivery`: al llegar a 10 estudios el lote pasa a Cerrado. Un índice único parcial impide tener dos lotes abiertos (`schema.sql:2118,272`).

**30. ¿Cómo se prueba el SQL sin tocar la base compartida?**
En una base descartable (un proyecto de Supabase nuevo o un Postgres local), nunca contra la compartida. El procedimiento está en `docs/Operacion_y_despliegue.md`. Hoy el CI no ejecuta el SQL (`docs/estudio/08_seguridad_y_calidad.md`).

## F. Integraciones

**31. ¿Cuáles integraciones tienen cliente real?**
APIGen, SNOMED, CDSS, Familiograma, Cupones, Obras sociales, Avisos, Optimización de recorrido, FedEx, Mercado Pago (prueba) y el chatbot tienen cliente real implementado y probado con HTTP simulado. Solo ARCA y el permiso del Ministerio son simulados, porque no hay un servicio real al que conectarse (`docs/estudio/06_integraciones.md`). En vivo no probamos ninguno.

**32. ¿Cómo se pasa de simulador a real?**
Poniendo `INTEGRACION_<MODULO>=real` y las variables de URL y clave en el entorno del backend. No hay cambios de código.

**33. ¿Cómo se paga con Mercado Pago?**
Con Checkout Pro: el paciente paga en el sitio de Mercado Pago y vuelve. Las cuotas las maneja Mercado Pago y la plataforma guarda un único pago con la cantidad de cuotas (`integrations/mercadopago.py:1-8`).

**34. ¿Por qué no usan webhooks de Mercado Pago?**
Porque el servidor de desarrollo no tiene URL pública. La plataforma consulta el pago por su id cuando el paciente vuelve, y hay un botón de respaldo "Ya pagué" (`mercadopago.py:3-5`; `frontend/src/lib/mercadopago.ts:116`). Con el despliegue público se podría agregar un webhook.

**35. ¿Cómo funciona FedEx en el sistema?**
El administrativo programa el retiro y consulta el estado. Cuando FedEx informa RETIRADO, el lote y sus estudios pasan a En viaje a Corea (`logistics/service.py:581,673,724`). Es por consulta: no recibimos avisos.

**36. ¿Qué límite tiene el módulo de cupones?**
Admite un solo gerente médico por grupo: si otro intenta operar, el módulo responde 403 y lo traducimos a `gerente_distinto` (`integrations/cupones.py`). Lo mitigamos con `CUPONES_GERENTE_ID`: si está definido, siempre mandamos ese gerente (PR #147). Un paciente tiene un solo cupón por grupo.

**37. ¿Por qué el Ministerio es simulado?**
Porque la especificación pone a nuestro cargo "la API simulada del Ministerio de Salud" (`Especificacion_requerimientos_GenLab.md:34`). El CSV de pacientes y el permiso en PDF se generan en `logistics/ministry.py`.

## G. Testing

**38. ¿Qué cobertura de pruebas tienen?**
El 13/12/2026: 2348 pruebas en el backend (pasan todas), 135 en el chatbot y 824 en el frontend (820 pasan en Windows y 4 dependen del formato de fecha del sistema, que en el CI pasan). No medimos porcentaje de cobertura: no hay herramienta configurada en el CI.

**39. ¿Cómo prueban sin depender de Supabase ni de otros grupos?**
Con repositorios en memoria, un cliente de Supabase falso (`tests/fake_supabase.py`), dobles de integraciones (`tests/fakes.py`) y variables de entorno falsas fijadas en `tests/conftest.py`.

**40. ¿Qué corre el CI?**
En cada pull request y push a `main` o `develop`: backend (ruff, formato, pytest), chatbot (lo mismo) y frontend (lint, typecheck, tests y build) (`.github/workflows/ci.yml`).

**41. ¿Qué no está probado?**
Pruebas de navegador de punta a punta, los módulos de otros grupos en vivo, la ejecución del SQL en Postgres y la carga. Lo decimos en `08_seguridad_y_calidad.md`.

**42. ¿Cómo prueban las integraciones reales?**
Con HTTP simulado: `test_real_integrations.py`, `test_cupones_real.py`, `test_obras_sociales_real.py`, `test_avisos_real.py`. Eso valida que armamos bien los pedidos y tratamos los errores, no que el otro servicio responda hoy.

## H. Decisiones (algunas cuestionan)

**43. ¿Por qué tarjetas y no un mapa?**
El repo registra que no hay mapa (no hay librería de mapas) y que es un desvío declarado (D-1). El motivo no está escrito: a confirmar con el grupo. Costo: la especificación y cuatro casos de prueba piden mapa.

**44. ¿No era mejor un plan de cuotas propio con estado?**
Daba más control (cuotas vencidas, pendientes), pero obliga a cobrar cada cuota y a confiar en webhooks. Se decidió con el grupo que las maneje Mercado Pago (`docs/Recorrido_demo.md:256`). Costo: la plataforma no sabe si una cuota venció.

**45. ¿Por qué lógica en SQL y no en Python?**
Para que cambios que deben ser todo o nada lo sean de verdad, aun con pedidos simultáneos. Costo: reglas duplicadas en Python y en SQL, un esquema largo y la necesidad de mantenerlos iguales (`test_enums.py`, `test_schema.py`).

**46. ¿Por qué el backend usa la service role? ¿No es riesgoso?**
Simplifica: toda la autorización está en un lugar (`require_role`). El riesgo es que no hay una segunda barrera por tabla, y que la service role es un secreto crítico. Se mitiga con RLS sin políticas para la clave pública y sin exponerla al frontend.

**47. ¿Por qué hay un tablero con SVG propio y otro en Vue?**
El de la plataforma (React, SVG propio, `docs/Tablero_gerencia.md`) responde con la API `/tablero` y lee las tablas operativas: no necesita librería de gráficos ni carga previa. El de BI (#153) lee un warehouse en estrella y usa ECharts en una app Vue aparte (desvío D-15). El motivo de tener dos está **a confirmar con el grupo**: no hay una decisión escrita en el repo.

**48. ¿Por qué FedEx por consulta?**
La especificación dejó abierta la pregunta (decisión 3, `Especificacion_requerimientos_GenLab.md:63`) porque FedEx da una URL de estado. Con esa URL, consultar es lo que se puede hacer sin un callback público. Costo: el estado solo se refresca cuando alguien consulta.

## I. Qué haríamos distinto

**49. ¿Qué cambiarían de la integración con otros grupos?**
Cerraríamos los contratos antes de empezar. La especificación lo marca como la decisión pendiente número 1, y hasta el cierre solo probamos con simuladores.

**50. ¿Qué cambiarían de la base de datos?**
Consolidar `schema.sql`: acumula migraciones por apéndice y repite definiciones (`create_daily_route`, `register_study_resampling_atomic`). Y agregar un paso de CI que ejecute el SQL en un Postgres descartable.

**51. ¿Y del manejo de la documentación?**
Mantenerla junto al código. El README y la especificación se actualizaron para la entrega; `docs/Recorrido_demo.md` (sección 7) todavía dice que historia clínica y auditoría no existen y está pendiente de actualizar.

**52. ¿Y de las ramas y el historial?**
Hay muchas ramas con squash que git muestra como "no mergeadas". Mantener ramas más cortas y borrar las mergeadas simplificaría el estado del repo.

## J. Trabajo futuro

**53. ¿Qué agregarían primero?**
Webhooks de Mercado Pago con el despliegue público, estado por cuota si el PO lo exige, y ARCA real si se consigue CUIT y certificado de homologación (`docs/ARCA_SIMULADO.md`).

**54. ¿Cómo harían el tablero más escalable?**
El operativo lee la base transaccional (`modules/tablero/source_supabase.py`). El de BI ya lee un warehouse aparte, pero el backend trae todas las filas que cumplen el filtro, de a 1000 (`tablero_bi/repository.py:36-49`), y suma en Python: con muchos estudios convendría agregar en SQL (vistas o funciones) y programar `dw.refresh()` con un worker. Es una idea, no algo implementado.

**55. ¿Qué falta para producción real?**
Rotar las credenciales de FedEx del historial, probar los módulos de otros grupos en vivo, una política de contraseñas más fuerte, límite de pedidos y monitoreo. Despliegue previsto: Render, Vercel y Supabase (`docs/Despliegue.md`).

**56. ¿Qué pasa con el chatbot?**
Es un servicio independiente: una Edge Function de Supabase (contrato 2.0) que otros grupos consumen con `apikey` y token (`docs/Contrato_API_Chatbot.md`). Nuestro backend reenvía las consultas del paciente. Se describe pero no se modificó en esta etapa.

---

## K. Tablero de BI

**57. ¿Qué es el tablero de BI y en qué se diferencia del tablero de gerencia?**
Es una app Vue 3 aparte (`tablero-vue/`, puerto 5174) que muestra indicadores de los estudios: cantidad, presupuestado y cobrado, descuento por cupones, días hasta el resultado, tasa de rechazo y de remuestreo, estudios Pompe urgente y genes promedio, cortados por tiempo (con drill down de año a mes y día), patología, médico, obra social y estado. La diferencia es de dónde leen: el tablero de la plataforma lee las tablas operativas por `/tablero`; el de BI lee un warehouse (`dw`) por `/tablero-bi` (`tablero_bi/router.py:24-81`).

**58. ¿Qué es un modelo estrella y cuál es el grano de ustedes?**
Una tabla de hechos con las métricas rodeada de dimensiones que sirven para filtrar y agrupar. Acá el hecho es `dw.fact_study`, **una fila por estudio** (`warehouse.sql:86`), y las dimensiones son fecha, paciente, médico, patología, obra social y estado. Como un estudio puede tener varias patologías hay una tabla puente; por eso, al agrupar por patología, la suma de los grupos puede superar el total de estudios (`tablero_bi/service.py:6-8`).

**59. ¿Cómo se carga el warehouse? ¿Es automático?**
No. Se ejecuta a mano `select dw.refresh();` en Supabase: actualiza las dimensiones y borra y recarga los hechos (`warehouse.sql:138-246`), y aborta si el conteo no coincide con `studies`. No hay worker ni cron; el tablero muestra la fecha de la última carga (`/tablero-bi/ultima-carga`) para que se vea si está viejo. Es un desvío que figura en D-15 y en `docs/Pendientes.md`.

**60. ¿Por qué un data warehouse y no un data lake?**
Los datos son estructurados y ya viven en Postgres, y las preguntas del gerente son siempre las mismas (cuántos, cuánto, cuánto tardan, cortados por unas pocas dimensiones): un esquema fijo con claves y tipos es más simple y más fácil de validar que guardar archivos crudos para analizarlos después. Un lake tendría sentido con fuentes heterogéneas o sin esquema, que no tenemos. Es un argumento nuestro: **la decisión no está documentada en el repo** (a confirmar con el grupo).

**61. ¿Quién ve el tablero y cómo se protege?**
Solo el gerente médico y el administrador general. El backend lo exige en cada endpoint (`require_role`, `tablero_bi/router.py:24-28`), el schema `dw` está cerrado a `anon` y `authenticated` y solo lo lee la service role (`warehouse.sql:304-311`), y el login de la app Vue manda `allowed_roles` para que una cuenta sin acceso reciba 403 antes de que le llegue el código por mail (`acceso/service.py:224-225`). Ese filtro evita un paso inútil; la barrera real es la de cada endpoint. Punto abierto: el detalle muestra nombres de pacientes (`service.py:161`).

## No verificado

- Las preguntas 8, 43, 47, 60 y la parte de motivos de 5 dependen de lo que el grupo recuerde de las decisiones: el repo no lo documenta.
- Las cifras de tests (pregunta 38) salen de la corrida del 12/12/2026.
- Las preguntas 57 a 61 se contestaron leyendo el código del #153; no se ejecutó el warehouse ni se abrió el tablero con datos reales (`docs/Pendientes.md`).
