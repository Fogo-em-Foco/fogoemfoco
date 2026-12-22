import type { Language } from './strings'

// Horários sempre em UTC, o mesmo dia da FIRMS e o mesmo para quem abre o link em qualquer lugar.
function build(numbers: string, dates: string, monthStyle: '2-digit' | 'short', west: string, east: string) {
  const integer = new Intl.NumberFormat(numbers)
  const power = new Intl.NumberFormat(numbers, { minimumFractionDigits: 1, maximumFractionDigits: 1 })
  const degrees = new Intl.NumberFormat(numbers, { minimumFractionDigits: 4, maximumFractionDigits: 4 })
  const percent = new Intl.NumberFormat(numbers, { style: 'percent', maximumFractionDigits: 0 })
  const day = new Intl.DateTimeFormat(dates, { timeZone: 'UTC', day: '2-digit', month: monthStyle })
  const time = new Intl.DateTimeFormat(dates, { timeZone: 'UTC', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })

  return {
    integer: (value: number) => integer.format(value),
    power: (value: number) => `${power.format(value)} MW`,
    percent: (share: number) => percent.format(share),
    dateTime: (date: Date) => `${day.format(date)}, ${time.format(date)} UTC`,
    coordinates: ([lon, lat]: number[]) =>
      `${degrees.format(Math.abs(lat))}° ${lat >= 0 ? 'N' : 'S'}, ${degrees.format(Math.abs(lon))}° ${lon >= 0 ? east : west}`,
  }
}

export type Format = ReturnType<typeof build>

export const FORMATS: Record<Language, Format> = {
  en: build('en-US', 'en-GB', 'short', 'W', 'E'),
  pt: build('pt-BR', 'pt-BR', '2-digit', 'O', 'L'),
}
