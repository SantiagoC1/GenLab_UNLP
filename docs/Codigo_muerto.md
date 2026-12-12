# Código muerto y candidatos a limpieza

**Solo una lista. No se borró nada.** Revisado el 12/12/2026 contra `develop` (`252e1fa`) buscando referencias con `grep` en `backend/app`, `backend/scripts`, `backend/tests` y `frontend/src`. "Sin uso" significa que ningún archivo de producción lo importa; la búsqueda es por texto y puede perder usos dinámicos. Cada ítem necesita el OK del grupo antes de borrarse.

| Ítem | Qué es | Evidencia | Acción sugerida (a decidir) |
|---|---|---|---|
| `backend/app/integrations/ministerio_salud.py` | Adaptador del Ministerio (`obtener_ministerio_salud`), con el cliente real sin implementar | Solo lo importan tests (`backend/tests/test_integraciones.py:17`, `test_pdf_brand_simulators.py:11`). La simulación que se usa es `modules/logistics/ministry.py`. La variable `INTEGRACION_MINISTERIO_SALUD` no gobierna nada en producción | Borrarlo o conectarlo; si se borra, ajustar esos dos tests y la variable de `config.py` |
| `backend/app/modules/logistics/mock_delivery.py`, `mock_fedex.py`, `mock_repository.py` (`mock_ministry.py` solo en un test) | Mocks de desarrollo de logística dentro del árbol de la aplicación | Se importan entre sí y desde `bioinformatica/mock_*.py` y `notifications/mock_service.py`; ningún router ni `main.py` los usa. `mock_ministry` lo usa `tests/test_pdf_brand_simulators.py:20` | Mover a `tests/` o borrar |
| `backend/app/modules/bioinformatica/mock_service.py`, `mock_reanalysis.py` | Mocks del módulo de bioinformática | Sin uso en producción; `mock_service` lo usa un test (`test_pdf_brand_simulators.py:43`) | Idem |
| `backend/app/modules/notifications/mock_service.py` | Mock de notificaciones | Sin uso en producción (el módulo real es `modules/avisos/`) | Borrar la carpeta `notifications/` |
| `backend/dev_logistics.py` | App de desarrollo aparte para logística | Solo aparece en `docs/Informe_nuevos_requerimientos_GenLab.md`; ningún script, Makefile ni CI la usa | Borrar o documentar |
| `frontend/src/lib/mockIdentity.ts` | Identidad simulada del frontend | Ningún archivo de `frontend/src` lo importa | Borrar |
| `backend/app/models/`, `backend/alembic/versions/`, `backend/app/modules/logistica/` | Carpetas vacías | **No están en git** (git no versiona carpetas vacías): existen solo en esta copia de trabajo. En un clon limpio no aparecen | Borrar la copia local |
| `backend/app/dev_demo.py` | Datos de demostración en memoria | Se carga solo con `DEV_AUTH=true` y `DEV_SEED_DEMO=true` (`dev_demo.py`, `main.py`). No es muerto, pero sirve únicamente para desarrollo | Mantener; documentar que no se usa en producción |
| `chatbot/` (FastAPI 1.0) | Servicio heredado | Sigue en `docker-compose.yml` y en el CI; el contrato vigente es la Edge Function (`README.md`) | Decidir con el grupo; **no se toca** (regla del chatbot) |

**No es código muerto** (verificado): `frontend/src/components/Table.tsx` lo importa `frontend/src/components/charts/ChartFigure.tsx:2`. Quedó descartado como candidato.

Otros restos locales que git ignora y no hay que commitear: `.env`, `.env.bak`, `backend/.env.bak`, `.backend.log`, `.chatbot.log`, `.frontend.log`, `backend/genlab_backend.egg-info/`, `frontend/dist/`.

Además, `supabase/schema.sql` define dos veces `create_daily_route` y `register_study_resampling_atomic` (vale la última); consolidarlo es una limpieza posible, no código muerto.
