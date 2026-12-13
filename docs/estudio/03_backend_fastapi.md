# 03. Backend FastAPI

## En 1 minuto

El backend es una app FastAPI (`backend/app/main.py`) que registra 15 routers, uno por módulo. Cada endpoint declara qué rol lo puede usar con `Depends(require_role(...))` (`backend/app/core/security.py`). Las reglas de negocio están en servicios y, cuando una regla no se cumple, lanzan `BusinessRuleError` con un código HTTP y un `code` que el frontend entiende. La configuración sale de variables de entorno (`backend/app/core/config.py`, clase `Settings`). Los tests usan simuladores y una base falsa en memoria, así que no tocan Supabase.

## Routers

`create_app()` (`backend/app/main.py:23`) crea `FastAPI`, agrega `CORSMiddleware` con `settings.cors_origins_lista`, registra los handlers de error, expone `GET /health` (`main.py:37`, devuelve `{"estado": "ok"}`) y hace `include_router` de los 15 módulos. Cada módulo es un paquete con `router.py`. Un router típico:

```python
# backend/app/modules/presupuesto_pago/router.py (resumen)
exigir_administrativo = require_role(Rol.ADMINISTRATIVO_LABORATORIO)   # línea 56
administrativo = [Depends(exigir_administrativo)]                       # línea 59

@router.get("/estudios-pendientes", dependencies=administrativo)       # línea 162
def listar_estudios_pendientes(servicio: Servicio): ...
```

Convención: `GET /<modulo>/ping` existe en varios módulos solo como prueba de humo (README, sección "Decisiones del esqueleto").

## Dependencias de FastAPI

`Depends` es el mecanismo de inyección de dependencias de FastAPI: una función que FastAPI ejecuta antes del endpoint y cuyo resultado se pasa como argumento.

| Dependencia | Qué hace | Dónde |
|---|---|---|
| `get_session_user` | lee el token `Bearer`, lo decodifica, busca al usuario y falla con `InvalidSession` si el token es inválido, vencido o el usuario está bloqueado | `core/security.py:78` |
| `get_current_user` | igual que la anterior, pero además rechaza con `MustChangePassword` si la persona tiene la contraseña inicial | `core/security.py:107` |
| `require_role(*roles)` | devuelve una dependencia que deja pasar solo a esos roles; si no, `Forbidden` (403) | `core/security.py:118` |
| `obtener_servicio...` | arman el servicio con su repositorio e integraciones | `presupuesto_pago/router.py:67-150` |

Tokens: `create_token` (línea 36) y `decode_token` (línea 53) (HS256, librería `jwt`) firman con `SECRET_KEY`, que debe tener al menos 32 caracteres (`MIN_SECRET_LENGTH`). Hay dos tipos: `session` (el que manda el frontend) y `challenge` (el paso intermedio del login con código). Un token de un tipo no sirve para el otro (`decode_token`).

`DEV_AUTH=true` (solo desarrollo) hace que `get_session_user` acepte el encabezado `X-Dev-Role` sin contraseña (`core/dev_auth.py`). Con `false`, que es lo que corresponde en producción, ese encabezado se ignora.

## Servicios

Un servicio es una clase o módulo con las reglas. Ejemplos:

- `PresupuestoServicio` (`presupuesto_pago/servicio.py:23`): emite el presupuesto con `calcular_importe` (`tarifa.py`).
- `MercadoPagoServicio` (`presupuesto_pago/mercadopago.py`): crea el cobro y confirma el pago consultando a Mercado Pago.
- `AutorizacionServicio` (`presupuesto_pago/autorizacion.py`): autoriza o rechaza por obra social.
- `consulta_medica/service.py`: alta del paciente y del estudio, Pompe urgente (`is_pompe_urgent`, línea 228), `change_study_state` (línea 420).

Los servicios no conocen HTTP: reciben datos, aplican reglas y lanzan errores de negocio. Eso es lo que permite probarlos sin levantar el servidor.

## Esquemas (Pydantic)

Los esquemas validan la entrada y definen la salida. Ejemplo: `AplicarCuponEntrada` (`presupuesto_pago/schemas.py:60`) exige `codigo` de 1 a 64 caracteres. Si la entrada es inválida, FastAPI lanza `RequestValidationError` y el handler de `core/errors.py` responde 422 con `{"detalle": "Revisá los datos ingresados.", "errors": [{"field": ..., "message": ...}]}`; el frontend lo muestra campo por campo (`ApiError.errors`, `frontend/src/lib/api.ts:17`).

## Errores de negocio

Todos heredan de `BusinessRuleError` (`backend/app/core/errors.py`):

| Clase | HTTP | Cuándo |
|---|---|---|
| `BusinessRuleError` | 409 (por defecto) | una regla del dominio impide la operación |
| `InvalidIntegration` | 503 | un módulo externo no responde; el mensaje es "El módulo externo '<x>' no está disponible." |
| `Unauthenticated` | 401 | credenciales o código incorrectos |
| `InvalidSession` | 401, `code="invalid_session"` | token ausente o vencido; el frontend cierra la sesión |
| `Forbidden` | 403 | sin permiso para esa acción |
| `MustChangePassword` | 403, `code="must_change_password"` | hay que cambiar la contraseña inicial |
| `AccountPendingApproval` | 403, `code="pending_approval"` | autoalta sin aprobar |
| `TooManyRequests` | 429 | demasiados pedidos de código seguidos |
| `AccountBlocked` | 423 | cuenta bloqueada por intentos fallidos |

La respuesta siempre usa la clave `detalle` (`errors.py`, `_business_rule_error`). El frontend la lee en `api.ts:60-85`.

## Configuración por entorno

`Settings` (`core/config.py`) usa `pydantic-settings` y lee `.env` si existe. Puntos que hay que saber:

- Un `INTEGRACION_<MODULO>` por cada módulo externo, con valor `simulador` (por defecto) o `real`. Hoy son: familiograma, snomed, cupones, cdss, apigen, obras_sociales, avisos, optimizacion_recorrido, fedex, ministerio_salud, mercadopago, arca, y `CHATBOT_INTEGRATION` para el chatbot.
- `INTEGRACION_MERCADOPAGO=real` exige definir `MERCADOPAGO_USD_RATE` a propósito: si falta, el backend no arranca (`_exigir_tasa_de_mercadopago`, `core/config.py:86`). Es para no cobrar 500 pesos por un presupuesto de 500 dólares.
- `MAX_FAILED_ATTEMPTS=5` (bloqueo), `SESSION_EXPIRE_MINUTES=30`, `CODE_EXPIRE_MINUTES=10`.
- `CORS_ORIGINS` admite varios orígenes separados por coma.
- `FRONTEND_URL` es a donde vuelve el paciente desde Mercado Pago.
- `SECRET_KEY` vacía o corta provoca `RuntimeError` al firmar un token (`core/security.py:23`).

## Tests y fakes

- `backend/tests/conftest.py` fija variables de entorno falsas antes de importar la app (`SUPABASE_URL=http://localhost:54321`, `DEV_AUTH=false`) y fuerza todas las integraciones a `simulador` (líneas 1-28), para que ningún test use credenciales reales.
- Fixtures: reemplazan repositorios con `app.dependency_overrides` (`conftest.py:46`) y la sesión con `dependency_overrides[get_session_user]` (`conftest.py:90`), que limpia al final (`conftest.py:94`).
- `backend/tests/fakes.py`: dobles de integraciones (`AvisosEspia`, `AvisosCaido`, `ObrasSocialesFalsa`, `MercadoPagoFalso`).
- `backend/tests/fake_supabase.py`: cliente de Supabase en memoria. Entiende `select`, `eq`, `in_`, `insert`, `update`, `delete`, y aplica los índices únicos (`UNIQUE_INDEXES`) para reproducir los errores de PostgREST.
- Cantidad real: `pytest` recolectó **2348 pruebas y pasaron las 2348** el 13/12/2026 sobre `develop` `827cc9a` (66 s); `ruff check` y `ruff format --check` sin observaciones.
- Calidad: `ruff check` y `ruff format --check` con `line-length = 100` (`pyproject.toml`), ambos en CI.

## Cómo se prueba un endpoint (patrón del repo)

```python
# backend/tests/test_health.py
def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"estado": "ok"}
```

`client` es un `TestClient` de FastAPI definido en `backend/tests/conftest.py:65`.

## No verificado

- La cifra de tests sale de la corrida del 12/12/2026 sobre `develop` `827cc9a`; puede cambiar con nuevos commits.
