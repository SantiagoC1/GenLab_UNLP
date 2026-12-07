import { describe, expect, it } from 'vitest'
import { formatDuration } from './studies'

describe('formatDuration', () => {
  it.each([
    [30, 'menos de 1 min'],
    [45 * 60, '45 min'],
    [2 * 3600, '2 h'],
    [2 * 3600 + 15 * 60, '2 h 15 min'],
    [86400, '1 d'],
    [2 * 86400 + 3 * 3600, '2 d 3 h'],
  ])('escribe %i segundos como "%s"', (seconds, text) => {
    expect(formatDuration(seconds)).toBe(text)
  })
})
