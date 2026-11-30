// Checks WCAG AA contrast for the brand token pairs. No dependencies.
// Reads the token values from src/index.css so the check cannot drift from the real theme.
// Usage: node scripts/check-contrast.mjs   (exit code 1 if any pair fails)
import { readFileSync } from 'node:fs'

const css = readFileSync(new URL('../src/index.css', import.meta.url), 'utf8')
const tokens = {}
for (const m of css.matchAll(/--color-([a-z0-9-]+):\s*(#[0-9a-fA-F]{6})\s*;/g)) tokens[m[1]] = m[2]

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
for (const s of surfaces) {
  for (const t of ['ink', 'ink-soft', 'muted', 'brand']) check(`${t} on ${s}`, t, s, 4.5)
}
check('white on brand (primary button)', '#ffffff', 'brand', 4.5)
check('white on brand-strong (hover)', '#ffffff', 'brand-strong', 4.5)
check('white on ink', '#ffffff', 'ink', 4.5)
check('brand on brand-soft (chip)', 'brand', 'brand-soft', 4.5)
check('brand-strong on brand-soft (chip)', 'brand-strong', 'brand-soft', 4.5)
check('signal on panel', 'signal', 'panel', 4.5)
for (const status of ['ok', 'error', 'warn', 'info']) {
  check(`${status} on panel`, status, 'panel', 4.5)
  check(`${status} on bg`, status, 'bg', 4.5)
  for (const [a, base] of [
    [0.1, 'panel'],
    [0.15, 'panel'],
    [0.1, 'bg'],
  ]) {
    check(`${status} on ${status}/${a * 100}% over ${base}`, status, over(status, a, base), 4.5)
  }
}
// Control borders and focus ring are non-text UI: 3:1 against what they touch.
for (const s of surfaces) check(`line (field border) on ${s}`, 'line', s, 3)
check('brand (focus ring) on panel', 'brand', 'panel', 3)
check('brand (focus ring) on bg', 'brand', 'bg', 3)
check('placeholder (muted) on panel', 'muted', 'panel', 4.5)

const pad = (s, n) => String(s).padEnd(n)
console.log(pad('pair', 46) + pad('fg', 9) + pad('bg', 9) + pad('ratio', 8) + 'min   result')
for (const r of rows) {
  console.log(
    pad(r.label, 46) +
      pad(r.fg, 9) +
      pad(r.bg, 9) +
      pad(r.ratio.toFixed(2), 8) +
      pad(r.min, 6) +
      (r.ok ? 'PASS' : 'FAIL'),
  )
}
const failed = rows.filter((r) => !r.ok)
console.log(`\n${rows.length - failed.length}/${rows.length} pairs pass`)
process.exit(failed.length ? 1 : 0)
