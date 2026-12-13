// Checks WCAG AA contrast for the token pairs of BOTH themes. No dependencies.
// Reads the values from src/index.css (the light theme in @theme, the dark one in
// :root[data-theme='dark']) so the check can not drift from the real themes. It also checks that
// the dark theme defines every token of the light one: both come from the same names.
// Usage: node scripts/check-contrast.mjs   (exit code 1 if any pair fails or a token is missing)
//
// Minimums: body text and placeholders 4.5:1; large text and the borders of controls (non-text UI)
// 3:1. A status color is always paired with an icon or text in the components, never alone.
import { readFileSync } from 'node:fs'

const css = readFileSync(new URL('../src/index.css', import.meta.url), 'utf8')

function readTokens(block) {
  const tokens = {}
  for (const m of block.matchAll(/--color-([a-z0-9-]+):\s*(#[0-9a-fA-F]{6})\s*;/g)) {
    tokens[m[1]] = m[2]
  }
  return tokens
}
const lightBlock = css.match(/@theme\s*\{([\s\S]*?)\n\}/)?.[1] ?? ''
const darkBlock = [...css.matchAll(/:root\[data-theme='dark'\]\s*\{([\s\S]*?)\n\}/g)]
  .map((m) => m[1])
  .join('\n')
const themes = { light: readTokens(lightBlock), dark: readTokens(darkBlock) }

const rgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16))
const toHex = (c) => '#' + c.map((v) => Math.round(v).toString(16).padStart(2, '0')).join('')
const lum = (hex) => {
  const [r, g, b] = rgb(hex).map((v) => {
    const s = v / 255
    return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4
  })
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}
const ratio = (a, b) => {
  const [hi, lo] = [lum(a), lum(b)].sort((x, y) => y - x)
  return (hi + 0.05) / (lo + 0.05)
}

const pad = (s, n) => String(s).padEnd(n)
let failures = 0

// Both themes must come from the same token names.
const missing = Object.keys(themes.light).filter((t) => !(t in themes.dark))
const extra = Object.keys(themes.dark).filter((t) => !(t in themes.light))
console.log(
  `tokens: light ${Object.keys(themes.light).length}, dark ${Object.keys(themes.dark).length}`,
)
if (missing.length || extra.length) {
  failures += missing.length + extra.length
  if (missing.length) console.log(`FAIL: the dark theme does not define: ${missing.join(', ')}`)
  if (extra.length)
    console.log(`FAIL: the dark theme defines tokens the light one lacks: ${extra.join(', ')}`)
} else {
  console.log('both themes define the same token names: PASS')
}

for (const [theme, tokens] of Object.entries(themes)) {
  // A token at `alpha` laid over a base color, as the browser paints bg-error/10.
  const over = (token, alpha, base) => {
    const f = rgb(tokens[token])
    const b = rgb(tokens[base])
    return toHex(f.map((v, i) => v * alpha + b[i] * (1 - alpha)))
  }
  const get = (t) => (t.startsWith('#') ? t : tokens[t])
  const rows = []
  const check = (label, fg, bg, min) => {
    const r = ratio(get(fg), get(bg))
    rows.push({ label, fg: get(fg), bg: get(bg), ratio: r, min, ok: r >= min })
  }

  const surfaces = ['bg', 'panel', 'panel-2']
  // Body text and placeholders: 4.5:1 on every surface.
  for (const s of surfaces) {
    for (const t of ['ink', 'ink-soft', 'muted', 'brand']) check(`${t} on ${s}`, t, s, 4.5)
    check(`placeholder (muted) on ${s}`, 'muted', s, 4.5)
  }
  check('ink on code', 'ink', 'code', 4.5)
  check('muted on code', 'muted', 'code', 4.5)
  // Filled controls and the text on them.
  check('on-brand on brand-solid (primary button)', 'on-brand', 'brand-solid', 4.5)
  check('on-brand on brand-hover (hover)', 'on-brand', 'brand-hover', 4.5)
  check('on-error on error (danger button)', 'on-error', 'error', 4.5)
  // Chips and highlights.
  for (const soft of ['brand-soft', 'brand-tint']) {
    check(`brand on ${soft}`, 'brand', soft, 4.5)
    check(`brand-strong on ${soft}`, 'brand-strong', soft, 4.5)
    check(`ink on ${soft}`, 'ink', soft, 4.5)
  }
  check('muted on brand-soft', 'muted', 'brand-soft', 4.5)
  check('panel on ink (tooltip of the menu)', 'panel', 'ink', 4.5)
  check('signal on panel', 'signal', 'panel', 4.5)
  check('signal on bg', 'signal', 'bg', 4.5)
  // Status colors as text: on the surfaces, on their soft background and on the tinted overlays.
  for (const status of ['ok', 'error', 'warn', 'info']) {
    for (const s of surfaces) check(`${status} on ${s}`, status, s, 4.5)
    check(`${status} on ${status}-soft`, status, `${status}-soft`, 4.5)
    check(`ink on ${status}-soft`, 'ink', `${status}-soft`, 4.5)
    check(`muted on ${status}-soft`, 'muted', `${status}-soft`, 4.5)
    for (const [a, base] of [
      [0.1, 'panel'],
      [0.15, 'panel'],
      [0.1, 'bg'],
    ]) {
      check(`${status} on ${status}/${a * 100}% over ${base}`, status, over(status, a, base), 4.5)
    }
  }
  // Non-text UI: the border of a field, the focus ring, the icon that goes with a status.
  for (const s of surfaces) {
    check(`line (field border) on ${s}`, 'line', s, 3)
    check(`brand (focus ring) on ${s}`, 'brand', s, 3)
  }
  for (const status of ['ok', 'error', 'warn', 'info'])
    check(`${status} (icon) on panel`, status, 'panel', 3)
  check('line (field border) on brand-soft', 'line', 'brand-soft', 3)
  // Text selected by the user.
  if (theme === 'light') check('white on brand-solid (selection)', '#ffffff', 'brand-solid', 4.5)
  else
    check('ink on magenta/35% over panel (selection)', 'ink', over('magenta', 0.35, 'panel'), 4.5)

  console.log(`\n=== ${theme} theme ===`)
  console.log(pad('pair', 50) + pad('fg', 9) + pad('bg', 9) + pad('ratio', 8) + 'min   result')
  for (const r of rows) {
    console.log(
      pad(r.label, 50) +
        pad(r.fg, 9) +
        pad(r.bg, 9) +
        pad(r.ratio.toFixed(2), 8) +
        pad(r.min, 6) +
        (r.ok ? 'PASS' : 'FAIL'),
    )
  }
  const failed = rows.filter((r) => !r.ok)
  failures += failed.length
  console.log(`${theme}: ${rows.length - failed.length}/${rows.length} pairs pass`)
}

console.log(failures ? `\n${failures} failure(s)` : '\nAll pairs pass in both themes')
process.exit(failures ? 1 : 0)
