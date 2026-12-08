import { useEffect, useMemo, useState } from 'react'
import { Button } from '../../components/Button'
import {
  buildFedexScheduledAt,
  getOperationalDate,
} from '../../lib/logistics'

type Props = {
  value: string
  onChange: (value: string) => void
  holidays: string[]
  disabled?: boolean
}

const WEEKDAYS = ['Lu', 'Ma', 'Mi', 'Ju', 'Vi']

const TIME_OPTIONS = Array.from({ length: 19 }, (_, index) => {
  const totalMinutes = 9 * 60 + index * 30
  const hours = Math.floor(totalMinutes / 60)
  const minutes = totalMinutes % 60

  return `${String(hours).padStart(2, '0')}:${String(minutes).padStart(2, '0')}`
})

function toDateKey(year: number, month: number, day: number): string {
  return [
    year,
    String(month + 1).padStart(2, '0'),
    String(day).padStart(2, '0'),
  ].join('-')
}

function getCalendarMonth(dateKey: string): Date {
  const [year, month] = dateKey.split('-').map(Number)

  return new Date(Date.UTC(year, month - 1, 1))
}

function isPastTime(
  dateKey: string,
  time: string,
  now: number = Date.now(),
): boolean {
  if (!dateKey || !time) {
    return false
  }

  try {
    const scheduledAt = buildFedexScheduledAt(`${dateKey}T${time}`)

    return new Date(scheduledAt).getTime() <= now
  } catch {
    return true
  }
}

function isBusinessDate(
  dateKey: string,
  holidays: Set<string>,
): boolean {
  if (!dateKey || holidays.has(dateKey)) {
    return false
  }

  const date = new Date(`${dateKey}T00:00:00Z`)

  if (Number.isNaN(date.getTime())) {
    return false
  }

  const weekday = date.getUTCDay()

  return weekday !== 0 && weekday !== 6
}

export default function FedexDateTimePicker({
  value,
  onChange,
  holidays,
  disabled = false,
}: Props) {
  const [selectedDate = '', selectedTime = ''] = value.split('T')

  const [now, setNow] = useState(() => Date.now())

  const operationalDate = getOperationalDate(new Date(now))

  const [visibleMonth, setVisibleMonth] = useState(() =>
    getCalendarMonth(
      selectedDate || getOperationalDate(),
    ),
  )

  const holidaySet = useMemo(
    () => new Set(holidays),
    [holidays],
  )

  useEffect(() => {
    const interval = window.setInterval(() => {
      setNow(Date.now())
    }, 1000)

    return () => window.clearInterval(interval)
  }, [])

  useEffect(() => {
    if (!value) {
      return
    }

    const isValidSelection =
      selectedDate >= operationalDate &&
      isBusinessDate(selectedDate, holidaySet) &&
      TIME_OPTIONS.includes(selectedTime) &&
      !isPastTime(selectedDate, selectedTime, now)

    if (!isValidSelection) {
      onChange('')
    }
  }, [
    value,
    selectedDate,
    selectedTime,
    operationalDate,
    holidaySet,
    now,
    onChange,
  ])

  const year = visibleMonth.getUTCFullYear()
  const month = visibleMonth.getUTCMonth()

  const daysInMonth = new Date(
    Date.UTC(year, month + 1, 0),
  ).getUTCDate()

  const firstWeekday = new Date(
    Date.UTC(year, month, 1),
  ).getUTCDay()

  const weekdayOffset =
    firstWeekday === 0 || firstWeekday === 6
      ? 0
      : firstWeekday - 1

  const cells: (number | null)[] = [
    ...Array.from(
      { length: weekdayOffset },
      () => null,
    ),
    ...Array.from(
      { length: daysInMonth },
      (_, index) => index + 1,
    ).filter((day) => {
      const weekday = new Date(
        Date.UTC(year, month, day),
      ).getUTCDay()

      return weekday !== 0 && weekday !== 6
    }),
  ]

  while (cells.length % 5 !== 0) {
    cells.push(null)
  }

  const currentMonth = getCalendarMonth(operationalDate)

  const previousMonth = new Date(
    Date.UTC(year, month - 1, 1),
  )

  const canGoPrevious =
    previousMonth.getTime() >= currentMonth.getTime()

  function changeMonth(offset: number) {
    const nextMonth = new Date(
      Date.UTC(year, month + offset, 1),
    )

    const currentOperationalMonth = getCalendarMonth(
      getOperationalDate(),
    )

    if (
      disabled ||
      nextMonth.getTime() < currentOperationalMonth.getTime()
    ) {
      return
    }

    setVisibleMonth(nextMonth)
  }

  function selectDate(dateKey: string) {
    if (
      disabled ||
      dateKey < getOperationalDate() ||
      !isBusinessDate(dateKey, holidaySet)
    ) {
      return
    }

    const validTime = TIME_OPTIONS.find(
      (time) => !isPastTime(dateKey, time),
    )

    if (!validTime) {
      return
    }

    const nextTime =
      selectedTime &&
      TIME_OPTIONS.includes(selectedTime) &&
      !isPastTime(dateKey, selectedTime)
        ? selectedTime
        : validTime

    onChange(`${dateKey}T${nextTime}`)
  }

  function selectTime(time: string) {
    if (
      disabled ||
      !selectedDate ||
      !isBusinessDate(selectedDate, holidaySet)
    ) {
      return
    }

    if (!time) {
      onChange('')
      return
    }

    if (
      !TIME_OPTIONS.includes(time) ||
      isPastTime(selectedDate, time)
    ) {
      return
    }

    onChange(`${selectedDate}T${time}`)
  }

  const monthLabel = visibleMonth.toLocaleDateString('es-AR', {
    month: 'long',
    year: 'numeric',
    timeZone: 'UTC',
  })

  return (
    <div className="space-y-4">
      <div className="max-w-sm rounded-xl border border-hair bg-panel p-4">
        <div className="mb-4 flex items-center justify-between">
          <Button
            variant="secondary"
            aria-label="Mes anterior"
            disabled={disabled || !canGoPrevious}
            onClick={() => changeMonth(-1)}
          >
            ‹
          </Button>

          <h3 className="font-semibold capitalize">
            {monthLabel}
          </h3>

          <Button
            variant="secondary"
            aria-label="Mes siguiente"
            disabled={disabled}
            onClick={() => changeMonth(1)}
          >
            ›
          </Button>
        </div>

        <div className="grid grid-cols-5 gap-1 text-center">
          {WEEKDAYS.map((weekday) => (
            <div
              key={weekday}
              className="py-2 text-xs font-semibold text-muted"
            >
              {weekday}
            </div>
          ))}

          {cells.map((day, index) => {
            if (day === null) {
              return <div key={`empty-${index}`} />
            }

            const dateKey = toDateKey(year, month, day)

            const isHoliday = holidaySet.has(dateKey)

            const isPast = dateKey < operationalDate

            const hasAvailableTime = TIME_OPTIONS.some(
              (time) => !isPastTime(dateKey, time, now),
            )

            const isUnavailable =
              isHoliday || isPast || !hasAvailableTime

            const isSelected = selectedDate === dateKey

            const tooltip = isHoliday
              ? 'Feriado'
              : isPast || !hasAvailableTime
                ? 'Fecha no disponible'
                : undefined

            return (
              <div
                key={dateKey}
                title={tooltip}
                className="relative"
              >
                <button
                  type="button"
                  disabled={disabled || isUnavailable}
                  aria-label={`${day} de ${monthLabel}${tooltip ? ` - ${tooltip}` : ''}`}
                  aria-pressed={isSelected}
                  onClick={() => selectDate(dateKey)}
                  className={[
                    'h-10 w-full rounded-lg text-sm transition-colors',
                    isSelected
                      ? 'bg-brand-solid font-semibold text-on-brand'
                      : isUnavailable
                        ? 'cursor-not-allowed bg-panel-2 text-muted'
                        : 'hover:bg-brand-soft',
                    isHoliday ? 'line-through' : '',
                  ].join(' ')}
                >
                  {day}
                </button>
              </div>
            )
          })}
        </div>

        <div className="mt-4 flex flex-wrap gap-3 text-xs text-muted">
          <span>Gris: no disponible</span>
          <span className="line-through">
            Tachado: feriado
          </span>
        </div>
      </div>

      <div className="max-w-sm">
        <label
          htmlFor="fedex-pickup-time"
          className="mb-2 block text-sm font-medium"
        >
          Horario de retiro
        </label>

        <select
          id="fedex-pickup-time"
          value={selectedTime}
          disabled={
            disabled ||
            !selectedDate ||
            !isBusinessDate(selectedDate, holidaySet)
          }
          onChange={(event) => selectTime(event.target.value)}
          className="w-full rounded-lg border border-line bg-panel p-3 disabled:bg-panel-2"
        >
          <option value="">
            Seleccioná un horario
          </option>

          {TIME_OPTIONS.map((time) => (
            <option
              key={time}
              value={time}
              disabled={isPastTime(selectedDate, time, now)}
            >
              {time}
            </option>
          ))}
        </select>

        <p className="mt-2 text-xs text-muted">
          Horarios disponibles: de 9:00 a 18:00,
          cada 30 minutos, en horario argentino.
        </p>
      </div>
    </div>
  )
}