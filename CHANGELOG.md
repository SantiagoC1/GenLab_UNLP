# CHANGELOG

Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/). Las referencias `#n` son pull requests del repositorio. Se armó el 12/12/2026 a partir del historial de `develop` (`252e1fa`); `main` solo tiene el commit de la cátedra (`a51af7a`).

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
- **Tablero de gerencia** con API `GET /tablero/...` y gráficos SVG (#129, #132).
- **Interfaz:** paleta de marca, tema oscuro, componentes compartidos, pantalla de inicio por rol y rediseño de turnos (#99, #110, #111, #138, #140, #142, #143, #144).
- **Operación:** `docker-compose` con perfil de workers, `render.yaml`, `backend/Dockerfile.prod`, `frontend/vercel.json`, datos de demostración (`make seed`) y guion de la demo (#106, #123).
- **Documentación:** especificación, desvíos, matriz de trazabilidad, casos de prueba, operación y despliegue, pendientes, y guía de estudio para el coloquio (`docs/estudio/`).

### Cambiado
- El selector de rol del frontend se eliminó: cada persona ve el menú de su rol (#117).
- El pago simulado se rechaza cuando Mercado Pago es real (#119).
- Los módulos externos caídos se muestran en palabras simples y no se reintentan (#113).
- `MERCADOPAGO_USD_RATE` es obligatoria con Mercado Pago real.
- Se corrigieron errores de lint y tests intermitentes del frontend (#97, #104).

### Corregido
- Correcciones de la auditoría de los 43 escenarios (#145).
- Falta de `tzdata` en las dependencias del backend (#135).

### Conocido / sin resolver
- FedEx solo opera en modo real y por consulta (D-3).
- ARCA y el Ministerio de Salud no tienen cliente real.
- Sin estado por cuota; sin webhooks de Mercado Pago.
- Credenciales de FedEx viejas en el historial de git (commit `c91c2bf`): rotarlas.
- Ver `docs/Desvios.md` y `docs/Pendientes.md`.

## [Sin versionar] - hasta la entrega

- `main`: `a51af7a`, documentación de la cátedra y herramientas de carga de issues.
- `develop`: 70 merges de primer padre acumulados desde `chore/esqueleto` (#54).

## Propuesta de tag y release

- Tag anotado **`v1.0.0`** sobre el commit de merge a `main` (no antes de que el grupo cierre la checklist de `docs/Checklist_release.md`).
- Título de la release: "GenLab 1.0.0, entrega del coloquio". Cuerpo: esta sección, con el enlace a `docs/Desvios.md`.
- Comandos (los corre el grupo, no se ejecutaron): `git tag -a v1.0.0 -m "GenLab 1.0.0" <commit>` y luego `git push origin v1.0.0`, y crear la release en GitHub.
- Alternativa más prudente: `v1.0.0-rc.1` hasta ejecutar los casos de prueba manuales (hoy sin resultado registrado).
