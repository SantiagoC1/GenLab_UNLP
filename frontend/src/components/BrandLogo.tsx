import type { ImgHTMLAttributes } from 'react'
import { useTheme } from '../lib/theme'

const FILES = { icon: '02_icono', horizontal: '01_horizontal' } as const

/**
 * The GenLab logo in the version made for the current theme (the brand has a light and a dark
 * one). The files are the ones of the brand, unchanged: only which one is shown depends on the theme.
 */
export function BrandLogo({
  variant,
  ...img
}: { variant: keyof typeof FILES } & Omit<ImgHTMLAttributes<HTMLImageElement>, 'src'>) {
  const { resolved } = useTheme()
  return <img src={`/brand/${FILES[variant]}_${resolved}_transparente.svg`} {...img} />
}
