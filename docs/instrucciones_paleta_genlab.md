# Instrucciones para Claude Code: paleta clara de GenLab en la plataforma

## Contexto

La plataforma (repo `GenLab_UNLP`, carpeta `frontend/`, React + Vite + Tailwind v4) hoy usa grises `slate` y un acento verde azulado (`teal-700`). La marca nueva de GenLab ya tiene paleta, y la versión clara (la «blanca») es la que va en la plataforma. Hay que reemplazar el verde azulado por esa paleta, sin tocar el diseño, la lógica ni los textos.

La presentación del chatbot (otro repo) ya usa esta misma paleta en su tema claro. No tocarla.

## Reglas

- Código en inglés (archivos, variables, clases, comentarios). El texto visible queda en español.
- **No cambiar lógica, rutas, props, tests ni textos.** Solo colores y los logos.
- Rama aparte: `feature/brand-palette`, que salga de `develop` **después** de que mergeen las ramas de mis compañeros, para no generar conflictos. Antes de empezar, `git fetch` y decime si `develop` ya tiene `Layout.tsx` y el popup del chatbot (`ChatbotPopup.tsx`), que hoy viven en ramas distintas.
- **Avisarme antes de tocar cualquier archivo que esté modificado en las ramas abiertas de mis compañeros** (en especial `Layout.tsx`): mostrame primero la lista de archivos que vas a cambiar.
- Sin commits ni push salvo que lo pida. Sin línea «Co-Authored-By». Sin dependencias nuevas.
- Sin colores sueltos: todo sale de los tokens de abajo.

## 1. Tokens (Tailwind v4)

`frontend/src/index.css` hoy es solo `@import 'tailwindcss'`. Agregar un bloque `@theme` con estos tokens (nombres en inglés). Valores del tema claro:

```css
@import 'tailwindcss';

@theme {
  --color-bg: #F6F7FB;          /* page background */
  --color-panel: #FFFFFF;       /* cards and panels */
  --color-panel-2: #EEF0F8;     /* elevated panel, hover surfaces, assistant bubble */
  --color-hair: #D5D9E8;        /* borders and thin lines */
  --color-ink: #14122B;         /* main text */
  --color-muted: #5A5F73;       /* secondary text */
  --color-brand: #5B34D6;       /* accent, buttons, links, active states */
  --color-brand-strong: #4A27B8; /* hover of brand (see contrast note) */
  --color-brand-soft: #ECE8FB;  /* brand at ~10% on white: chips and highlights */
  --color-magenta: #C2257F;
  --color-cyan: #0E7C8B;
  --color-signal: #B4531A;      /* warm accent: once per screen at most */
  --color-code: #EAEDF6;

  /* Status colors, separate from the brand */
  --color-ok: #0E8A5F;
  --color-error: #C73A38;
  --color-warn: #9A6A12;
  --color-info: #0E7C8B;
}
```

Eso genera utilidades como `bg-brand`, `text-ink`, `border-hair`, `bg-panel-2`. Si `--color-brand-strong` o `--color-brand-soft` no pasan el contraste de abajo, ajustalos y decime los valores finales.

## 2. Reemplazos

Hoy el frontend usa (conteo aproximado): `slate-*` como neutros, `teal-*` como acento, y `red`, `green`, `amber` para estados. Reemplazar así, en todos los `.tsx` de `frontend/src/` (incluidos `Button`, `Alert`, `TextField`, `SelectField`, `RoleSelector`, `PersonFields`, `PantallaVacia`, `ChangePasswordForm`, `Layout`, `roles/`):

| Antes | Después |
|---|---|
| `bg-white` | `bg-panel` (y la página de fondo, `bg-bg`) |
| `bg-slate-50`, `bg-slate-100`, `hover:bg-slate-100`, `hover:bg-slate-50` | `bg-panel-2` / `hover:bg-panel-2` |
| `border-slate-200`, `border-slate-300`, `divide-slate-200` | `border-hair`, `divide-hair` |
| `text-slate-900`, `text-slate-800`, `text-slate-700` | `text-ink` |
| `text-slate-600`, `text-slate-500` | `text-muted` |
| `bg-slate-900` | `bg-ink` (con texto `text-white`) |
| `bg-teal-700` y `hover:bg-teal-800` (botón primario) | `bg-brand` y `hover:bg-brand-strong`, texto blanco |
| `text-teal-700`, `text-teal-800`, `text-teal-900` | `text-brand` |
| `bg-teal-50`, `border-teal-300` | `bg-brand-soft`, `border-brand/40` |
| `bg-red-50`, `border-red-300`, `border-red-500`, `text-red-700`, `text-red-800`, `text-red-900` | fondo `bg-error/10`, borde `border-error`, texto `text-error` |
| `bg-green-50`, `text-green-800` | `bg-ok/10`, `text-ok` |
| `bg-amber-200`, `border-amber-300`, `text-amber-900` | `bg-warn/15`, `border-warn`, `text-warn` |

Reglas de uso:

- Los **estados** (error, éxito, aviso) mantienen su propio color y siempre llevan texto o ícono, nunca solo color.
- El **naranja `signal`** solo para lo más importante de una pantalla (por ejemplo, el aviso de urgencia de Pompe si existe). Una vez por pantalla, nunca en botones comunes.
- **Sin degradés** en la plataforma. El degradé de la marca es de la presentación, no de la app.
- Foco visible: `focus-visible:ring-2 focus-visible:ring-brand` en botones y campos (hoy puede usar otro color).
- Si encontrás un color que no está en la tabla, no lo inventes: listalo y pregúntame.

## 3. Ventana del chatbot (`ChatbotPopup.tsx`)

- Burbuja del paciente: `bg-brand text-white`.
- Burbuja del asistente: `bg-panel-2 text-ink`.
- Cabecera de la ventana: `bg-brand text-white` o `bg-panel` con borde `border-hair`, lo que se parezca más a lo que hay hoy.
- Botón de enviar: igual que el botón primario.
- El mensaje de error del chatbot (503, 429) usa el color `error` o `warn` con su texto, como ahora.
- No cambiar nada del comportamiento ni de los textos. Los tests de `ChatbotPopup.test.tsx` tienen que pasar tal cual.

## 4. Logos y favicon

Los logos están en la carpeta de logos del proyecto de la presentación (`GenLab_logos` o similar, también en `Presentacion/public/brand/`). Buscalos, no asumas la ruta. Copiar solo lo necesario a `frontend/public/brand/`:

- Barra lateral o cabecera (`Layout.tsx`): `02_icono_light_transparente.svg` de 24 a 28 px junto al nombre «GenLab». Con `alt=""` (decorativo) si el texto «GenLab» ya está al lado.
- Pantalla de ingreso, si hay: `01_horizontal_light_transparente.svg`, de 160 a 220 px, con `alt="GenLab, genética y biotecnología"`.
- Pestaña del navegador (`frontend/index.html`): `05_favicon_dark_512.png` y `05_favicon_dark_32.png` como `<link rel="icon">`, y `05_avatar-app_dark.png` como `apple-touch-icon`. Si el de 32 px se ve pixelado, usá el de 512 escalado y dejame una nota.
- No deformar los logos, no cambiarles los colores, y dejar margen libre a su alrededor.

## 5. Contraste (obligatorio)

Verificar con un script (`frontend/scripts/check-contrast.mjs`, nuevo, sin dependencias) que todos los pares de texto y fondo cumplan WCAG AA: 4,5:1 para texto normal y 3:1 para texto grande y bordes de controles. Pares a verificar como mínimo:

- `ink`, `muted` y `brand` sobre `bg`, `panel` y `panel-2`.
- Blanco sobre `brand` y sobre `brand-strong` (botón primario, burbuja del paciente).
- `brand` sobre `brand-soft` (chips).
- `error`, `ok` y `warn` sobre sus fondos al 10 y 15 %.
- Bordes de campos (`hair`) contra el fondo: si no llegan a 3:1, los campos de formulario usan un borde más oscuro (por ejemplo `muted` al 60 %).

Si un par no llega, **ajustá el color del texto, no el del fondo**, y decime cuál cambiaste. Mostrame la tabla de resultados.

## 6. Verificación

1. Buscar en `frontend/src/` y `frontend/index.html` cualquier `teal-`, `slate-`, `emerald-` y colores en hex o `rgb()` sueltos: tienen que quedar solo los tokens (los `red`, `green` y `amber` reemplazados por `error`, `ok` y `warn`).
2. `npm run lint`, `npm test` y `npm run build` sin errores. Los tests no se modifican.
3. Capturas con Playwright (con mi Chrome, sin bajar navegadores) de cada pantalla a 1280×720 y 400×800: ingreso, cambio de contraseña, la vista de cada rol y el chatbot abierto con una conversación y con un error. Guardarlas en `docs/preview/brand/`.
4. Decirme qué revisaste a ojo y qué solo con medición automática.

## Qué no hacer

- No tocar la lógica, los endpoints, el backend, los tests ni los textos.
- No crear un modo oscuro ni un selector de tema.
- No tocar `Layout.tsx` ni otros archivos de ramas abiertas sin avisarme antes.
- No hacer commits ni push.
