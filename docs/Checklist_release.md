# Checklist: listo para `main`

Preparada el 12/12/2026 y actualizada el 13/12/2026 sobre `develop` (`827cc9a`, merge del #153, el tablero de BI). Todo lo que figura como "propuesto" lo ejecuta el grupo: en esta revisión no se hizo push, no se mergeó nada y no se tocó Supabase.

## 1. Estado verificado

Corrido en la copia de trabajo (Windows) el 12/12/2026, sin tocar Supabase (los tests usan fakes):

| Chequeo | Resultado |
|---|---|
| `pytest` en `backend/` | **2348 recolectadas, 2348 pasan** (66 s) |
| `ruff check` y `ruff format --check` en `backend/` | Sin observaciones (258 archivos formateados) |
| `pytest` en `chatbot/` (sin modificarlo) | **135 de 135 pasan** |
| `ruff check` y `ruff format --check` en `chatbot/` | Sin observaciones |
| `tsc --noEmit` en `frontend/` | Sin errores |
| `npm run lint` (ESLint y Prettier) | Sin observaciones |
| `vitest run` | **824 pruebas: 820 pasan y 4 fallan** (en una primera corrida fallaron 7 más, intermitentes bajo carga: pasaron al repetirlas solas). Las 4 fijas son de `frontend/src/roles/carrier/` (`DailyRoutePage.test.tsx` y `RetiroDeMuestrasPantalla.test.tsx`) y esperan el formato de fecha del locale, que en esta máquina Windows es distinto (`3/12/2026, 09:30:00`). La auditoría ya lo registraba (`docs/AUDITORIA_ESCENARIOS.md`, hallazgo 11) y el CI de GitHub sobre `develop` está en verde |
| `npm run build` | Compila (`tsc` y `vite build`) |
| `tablero-vue/`: `vue-tsc --noEmit`, `vitest run`, `prettier --check`, `vite build` | Sin errores; **19 pruebas pasan** de 19. El build avisa de un chunk de más de 500 kB (ECharts), sin consecuencias |
| Backend con variables de Mercado Pago exportadas en la terminal | `test_config.py` (2 pruebas) y `test_mercadopago_cliente.py` (1) fallan si el entorno de la terminal tiene `MERCADOPAGO_USD_RATE` y `MERCADOPAGO_ACCESS_TOKEN`: se reprodujo. Es del entorno local, no del código: el CI (sin esas variables) y una corrida limpia pasan (ver abajo) |
| CI de GitHub sobre `develop` | En verde; el run del HEAD actual `827cc9a` (#153, 13/12/2026) terminó en success. El CI **no cubre `tablero-vue/`** (solo backend, chatbot y frontend) |

**Las 3 fallas locales del backend que mencionó el informe del tablero no son reales.** Se reprodujeron exportando `MERCADOPAGO_USD_RATE` y `MERCADOPAGO_ACCESS_TOKEN` en la terminal (`test_config.py::test_el_mercadopago_real_exige_la_tasa_del_dolar`, `::test_el_simulador_no_exige_la_tasa` y `test_mercadopago_cliente.py::test_the_real_client_needs_the_token`): esas pruebas construyen `Settings` y toman las variables del entorno del proceso (el `conftest.py` no las limpia). Con una terminal sin esas variables pasan las 2348. Mejora posible, sin tocar código en esta etapa: que `conftest.py` borre esas variables.

Fallo conocido que conviene arreglar antes de depender de correr los tests en Windows: hacer el formato de fecha de esos tests independiente del locale (no se tocó código en esta etapa).

## 2. Ramas con posible trabajo sin mergear

Se compararon contra `develop` y contra los PR squash ya mergeados. **Ninguna tiene trabajo perdido que se pueda afirmar**:

| Rama | Equivalente ya en `develop` |
|---|---|
| `feature/88-89-mercadopago-checkout` | #98 (Mercado Pago con cuotas), #102 |
| `feature/90-resampling-by-admin` | #95 |
| `feat/arca-simulador` | #146 (27 de 28 archivos idénticos; el restante es `.env.example`) |
| `feature/turno-reminders` | Recordatorios persistentes, `turnos/reminders.py` y `reminder_worker.py` (#134); la rama usaba otro diseño (`recordatorios.py`) |
| `feature/brand-palette` | #99 y las bases de interfaz #138. `develop` tiene el mismo color de marca (`#5b34d6`) y ya sumó modo oscuro y más tokens. Difieren 12 archivos (Alert, Button, EmptyState, Layout, Modal, PageHeader, Skeleton, ToastProvider, `index.css`, `index.html`, `main.tsx`, `check-contrast.mjs`) porque `develop` los modificó después (Layout, 8 commits). **No vale la pena mergearla**: pisaría trabajo posterior |
| `feature/dev-login-redirect` | #100; el selector de rol que tocaba se eliminó en #117 |
| `fix/flaky-frontend-tests` | #104 (archivos idénticos) |
| `fix/lint-set-state-in-effect` | #97; el lint de `develop` pasa sin observaciones |

**`feat/seed-namespace`** (`--owner`, `--dry-run`, `SEED_DOCTOR_EMAIL`, Joel y su médico por cuenta real, estudio de reanálisis) ya entró en `develop` con el #149. `docs/coloquio-y-release` también está mergeada (#148). Ya no queda trabajo pendiente real en ramas remotas.

## 3. Cómo llevar todo a `main`

Situación: `main` tiene un solo commit (`a51af7a`, documentación de la cátedra) y `develop` le lleva **237 commits y 580 archivos**. El historial de commits sirve para mostrar el aporte de cada integrante.

| | Merge commit (`--no-ff`) | Squash |
|---|---|---|
| Historial | Conserva los 237 commits y las ramas de cada PR | Un solo commit enorme en `main` |
| Autoría | Cada integrante conserva sus commits (el aporte se ve en `git log` y en los gráficos de GitHub) | Toda la autoría queda en quien hace el merge |
| Revertir | Un `git revert -m 1 <merge>` deshace todo el release | Un `git revert <commit>` |
| Bisect y blame | Funcionan por commit | Pierden granularidad |
| Ruido | `main` muestra todos los commits intermedios, incluidos los de "fix" | Limpio, pero sin detalle |

**Recomendación: merge commit con `--no-ff`.** Es lo que mejor sirve para mostrar el aporte de cada integrante y deja el release revertible con un solo comando. **La decisión final es del grupo.**

Pasos propuestos (no ejecutados):

1. Hecho: `docs/coloquio-y-release` (#148) y `feat/seed-namespace` (#149) ya están en `develop`, con el CI en verde. Mergear por pull request, con revisión de al menos una persona (`CONTRIBUTING.md`), el cambio de docs de esta actualización.
2. Hecho: la decisión sobre `feat/seed-namespace` (entró en el #149).
3. Abrir un pull request `develop` a `main` y mergearlo con "Create a merge commit" en GitHub, o `git checkout main && git merge --no-ff develop` y luego push (lo hace el grupo).
4. Verificar el CI sobre `main` y proponer el tag (`CHANGELOG.md`, sección "Propuesta de tag y release").
5. Nota: `main` no tiene protección de rama (la API de GitHub responde "Branch not protected"). Conviene activarla (pull request obligatorio y CI) antes del merge.

## 4. Checklist final

Marcado: **[x]** verificado en esta revisión, **[ ]** pendiente o a decidir.

- [x] Backend: `pytest` y `ruff` en verde (2348 de 2348).
- [x] Chatbot (sin tocar): `pytest` y `ruff` en verde.
- [x] Frontend: `tsc`, `lint` y `build` en verde.
- [ ] Frontend: 4 tests dependen del locale de Windows (verde en el CI, a corregir).
- [x] CI de `develop` en verde (11/12/2026).
- [x] Ningún secreto en `.env.example`, `render.yaml`, `Dockerfile.prod`, `vercel.json` ni los docs nuevos (escaneo por patrones de claves, tokens y URLs con credenciales; los valores de `FEDEX_*` y de Supabase están vacíos o son placeholders).
- [ ] **Rotar las credenciales de FedEx del historial** (commits `c91c2bf` a `fbfd800`) antes de hacer público el repo. Decisión del grupo.
- [x] `DEV_AUTH=false` por defecto en `.env.example`, `config.py` y `render.yaml`.
- [x] `render.yaml` define `real` para los 11 módulos con cliente real (incluido `INTEGRACION_FEDEX`) y `simulador` solo para ARCA y el Ministerio, con las credenciales como variables secretas (`sync: false`) y sin valores.
- [ ] **Cargar en Render las credenciales** de cada módulo en `real` (tabla de `docs/Operacion_y_despliegue.md`, sección 2). Un módulo en `real` sin credenciales falla al usarse; si falta alguno, volverlo a `simulador` en el panel (FedEx no funciona en simulador).
- [ ] Definir `MERCADOPAGO_USD_RATE` (ARS por USD) en Render: sin ella el backend no arranca con Mercado Pago real.
- [x] `.env.example`: `MERCADOPAGO_USD_RATE` ya no vale 1; está comentada y marcada como obligatoria (un valor de 1 cobraría 1 peso por dólar). Revisados los demás valores de la plantilla (sin otros peligrosos).
- [ ] Reemplazar `CORS_ORIGINS` y `FRONTEND_URL` por la URL de Vercel en Render, y `VITE_API_URL` por la del backend en Vercel.
- [x] Documentación de release: `docs/Operacion_y_despliegue.md`, `docs/Desvios.md`, `docs/Matriz_trazabilidad.md`, `docs/Casos_de_prueba_B.md`, `docs/Pendientes.md`, `docs/Codigo_muerto.md`, `CHANGELOG.md`, `README.md` y la especificación actualizada.
- [ ] Casos de prueba **manuales** ejecutados y con resultado registrado (hoy figuran "No ejecutado" en `docs/Casos_de_prueba_B.md`).
- [ ] Probar los módulos de otros grupos en vivo (solo hay pruebas con HTTP simulado).
- [ ] `docs/Recorrido_demo.md`, sección 7, desactualizada (dice que historia clínica, auditoría y ARCA no existen).
- [ ] Probar `supabase/schema.sql` en una base descartable (procedimiento en `docs/Operacion_y_despliegue.md`, sección 9; no ejecutado).
- [ ] Activar la protección de rama de `main`.
- [x] `feat/seed-namespace` mergeada en el #149.
- [ ] Decidir la lista de `docs/Codigo_muerto.md` (no se borró nada).
- [ ] Ensayo de la demo con `npm run demo` y el seed (`docs/Recorrido_demo.md`).
- [ ] Confirmar con el grupo los puntos marcados "a confirmar" (motivo de las tarjetas en lugar del mapa, por qué hay dos tableros y si el warehouse con carga manual alcanza, camino de `make seed` con `SEED_*`).

### Tablero de BI (#153)

- [x] `supabase/warehouse.sql` revisado contra el código: esquema `dw` con `fact_study`, 6 dimensiones, puente de patologías, `dw.load_log`, `dw.v_study` y `dw.refresh()`; permisos revocados a `anon` y `authenticated` (líneas 304 a 311).
- [ ] Ejecutar `supabase/warehouse.sql` en Supabase (después de `schema.sql`; se puede repetir). **No está dentro de `schema.sql`**: quien arme la base solo con `schema.sql` no tiene el warehouse y `/tablero-bi/*` falla.
- [ ] En Supabase, Project Settings > API > Exposed schemas: agregar `dw` (sin eso el backend no lee el schema).
- [ ] Correr `select dw.refresh();` y comprobar `select * from dw.load_log order by id desc limit 1;`. Repetirlo antes de cada demostración: nada lo hace solo.
- [ ] Desplegar `tablero-vue/` (no tiene `vercel.json` ni entrada en `render.yaml`; propuesta en `docs/Despliegue.md`, sección 6) con `VITE_API_URL` apuntando al backend.
- [ ] Sumar la URL pública del tablero a `CORS_ORIGINS` en Render (separada por coma, sin barra final).
- [ ] Comprobar el warehouse con datos reales (lista en `docs/Pendientes.md`, sección "Tablero de BI"): conteo, idempotencia, claves, totales, drill down, tema claro y pantalla angosta.
- [ ] Decidir si `tablero-vue/` entra al CI y si el `dw.refresh()` pasa a un worker o cron.
