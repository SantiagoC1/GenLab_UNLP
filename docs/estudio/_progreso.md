# Progreso de la guía de estudio (docs/estudio/)

Estado: **etapa 1 completa** (archivos 01 a 11 escritos).

## Hecho
01 mapa del repo, 02 arquitectura, 03 backend, 04 frontend, 05 base de datos, 06 integraciones,
07 decisiones, 08 seguridad y calidad, 09 recorrido de un estudio, 10 preguntas (56), 11 cheat sheet.

## Hallazgos a tener presentes
- `modules/logistics/service.py`: programar y consultar el retiro de FedEx exigen `FedexReal`. Con `INTEGRACION_FEDEX=simulador` programar responde 503 `fedex_real_integration_required`.
- Hay dos tableros: el de React (SVG propio, `/tablero`) y, desde el #153, el de BI (warehouse `dw`, `/tablero-bi`, `tablero-vue/` con Vue y ECharts). Power BI no está en el repo. Por qué dos y la carga manual: "a confirmar con el grupo". Ver `12_tablero_bi.md`.
- La simulación del Ministerio vive en `modules/logistics/ministry.py`; `integrations/ministerio_salud.py` solo lo usan los tests.
- Mercado Pago no usa webhooks y exige `MERCADOPAGO_USD_RATE` con `real`.
- El seed lee `SEED_*` con `os.environ` (sin dotenv). `SEED_DOCTOR_EMAIL`, `--owner` y `--dry-run` ya están en `develop` (#149).
- README y `docs/Recorrido_demo.md` (sección 7) están desactualizados respecto de `develop`.

## Sin verificar en esta etapa
(Actualizado en la etapa 2) Se corrieron pytest, vitest, ruff, tsc, lint y build; ver `docs/Checklist_release.md`. No se abrió la app en el navegador ni se consultó Supabase.
