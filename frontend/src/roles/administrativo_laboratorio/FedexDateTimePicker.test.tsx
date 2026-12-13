import { render, screen } from '@testing-library/react'
import FedexDateTimePicker from './FedexDateTimePicker'

describe('FedexDateTimePicker', () => {
  it('offers the times from 09:00 to 17:30 and never 18:00', () => {
    render(<FedexDateTimePicker value="" onChange={() => {}} holidays={[]} />)

    const options = screen
      .getAllByRole('option')
      .map((option) => option.textContent)
      .filter((text) => /^\d\d:\d\d$/.test(text ?? ''))

    expect(options[0]).toBe('09:00')
    expect(options.at(-1)).toBe('17:30')
    expect(options).not.toContain('18:00')
  })
})
