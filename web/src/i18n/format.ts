import type { Language } from './strings'

// Horários sempre em UTC, o mesmo dia da FIRMS e o mesmo para quem abre o link em qualquer lugar.
function build(numbers: string, dates: string, monthStyle: '2-digit' | 'short', west: string, east: string) {
  const integer = new Intl.NumberFormat(numbers)
  const power = new Intl.NumberFormat(numbers, { minimumFractionDigits: 1, maximumFractionDigits: 1 })
  const degrees = new Intl.NumberFormat(numbers, { minimumFractionDigits: 4, maximumFractionDigits: 4 })
  const percent = new Intl.NumberFormat(numbers, { style: 'percent', maximumFractionDigits: 1 })
  const day = new Intl.DateTimeFormat(dates, { timeZone: 'UTC', day: '2-digit', month: monthStyle })
  const fullDay = new Intl.DateTimeFormat(dates, { timeZone: 'UTC', day: '2-digit', month: monthStyle, year: 'numeric' })
  const time = new Intl.DateTimeFormat(dates, { timeZone: 'UTC', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })

  return {
    decimal: (value: number) => power.format(value),
    integer: (value: number) => integer.format(value),
    power: (value: number) => `${power.format(value)}\u00a0MW`,
    latitude: (value: number) => `${power.format(Math.abs(value))}°\u00a0${value >= 0 ? 'N' : 'S'}`,
    percent: (share: number) => percent.format(share),
    /** Um dia UTC ("2026-12-20"): 20/12/2026 ou 20 Dec 2026. */
    day: (value: string) => fullDay.format(new Date(value)),
    shortDay: (value: string) => day.format(new Date(value)),
    hour: (date: Date) => `${time.format(date)} UTC`,
    dateTime: (date: Date) => `${day.format(date)}, ${time.format(date)} UTC`,
    coordinates: ([lon, lat]: number[]) =>
      `${degrees.format(Math.abs(lat))}° ${lat >= 0 ? 'N' : 'S'}, ${degrees.format(Math.abs(lon))}° ${lon >= 0 ? east : west}`,
  }
}

/** "12 min", "1 h 5 min" ou "2 d 3 h"; ``null`` abaixo de um minuto. Unidades iguais nos dois idiomas. */
export function formatAge(milliseconds: number): string | null {
  const minutes = Math.floor(milliseconds / 60_000)
  if (minutes < 1) return null
  const parts = [
    [Math.floor(minutes / 1440), 'd'],
    [Math.floor(minutes / 60) % 24, 'h'],
    [minutes % 60, 'min'],
  ].filter(([amount]) => amount !== 0)
  return parts
    .slice(0, 2)
    .map(([amount, unit]) => `${amount} ${unit}`)
    .join(' ')
}

export type Format = ReturnType<typeof build>

export const FORMATS: Record<Language, Format> = {
  en: build('en-US', 'en-GB', 'short', 'W', 'E'),
  pt: build('pt-BR', 'pt-BR', '2-digit', 'O', 'L'),
}
