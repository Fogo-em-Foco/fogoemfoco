import type { Language } from '../i18n/strings'

// Um dia é sempre o dia UTC, no formato da API: "2026-12-20".
const DAY_MS = 86_400_000
/** Hoje e os 29 dias anteriores, o mesmo limite de /api/focos. */
export const DAYS_SHOWN = 30

export type Selection = { kind: 'day'; day: string; isToday: boolean } | { kind: 'invalid' } | { kind: 'unavailable' }

export const dayOf = (time: number) => new Date(time).toISOString().slice(0, 10)
export const startOf = (day: string) => Date.parse(`${day}T00:00:00Z`)
export const shiftDay = (day: string, days: number) => dayOf(startOf(day) + days * DAY_MS)
export const daysBetween = (from: string, to: string) => Math.round((startOf(to) - startOf(from)) / DAY_MS)

/** /pt/20122026 é o dia 20/12/2026; /pt/ é hoje, seja qual for. */
export function selectionFromPath(path: string, today: string): Selection {
  const text = path.replace(/^\/(en|pt)(?=\/|$)/, '').replace(/^\/|\/$/g, '')
  if (!text) return { kind: 'day', day: today, isToday: true }
  const match = /^(\d{2})(\d{2})(\d{4})$/.exec(text)
  if (!match) return { kind: 'invalid' }
  const day = `${match[3]}-${match[2]}-${match[1]}`
  // 31/02 não existe: o JavaScript recusaria ou viraria março.
  if (Number.isNaN(startOf(day)) || dayOf(startOf(day)) !== day) return { kind: 'invalid' }
  const age = daysBetween(day, today)
  if (age < 0 || age >= DAYS_SHOWN) return { kind: 'unavailable' }
  return { kind: 'day', day, isToday: age === 0 }
}

export function pathForDay(language: Language, day: string, today: string): string {
  if (day === today) return `/${language}/`
  const [year, month, date] = day.split('-')
  return `/${language}/${date}${month}${year}`
}
