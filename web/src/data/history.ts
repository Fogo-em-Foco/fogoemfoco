import type { HistoryDay, HistoryResponse } from './types'

// Helpers do histórico diário (#10). As datas já são o dia civil de São Paulo
// (AAAA-MM-DD vindas do /api/historico): nada de conversão de fuso aqui.

export const HISTORY_DAYS = 30

/** "2026-12-20" → "20/12". */
export function dayMonth(isoDate: string): string {
  const [, month, day] = isoDate.split('-')
  return `${day}/${month}`
}

/** "2026-12-20" → "20/12/2026". */
export function fullDate(isoDate: string): string {
  const [year, month, day] = isoDate.split('-')
  return `${day}/${month}/${year}`
}

/** Soma ``offset`` dias a uma data AAAA-MM-DD, sem passar por fuso local. */
export function shiftDate(isoDate: string, offset: number): string {
  const [year, month, day] = isoDate.split('-').map(Number)
  return new Date(Date.UTC(year, month - 1, day + offset)).toISOString().slice(0, 10)
}

/** Último dia com ``is_complete === true``, para "Último dia completo" nunca mentir. */
export function lastCompleteDay(history: HistoryResponse): HistoryDay | null {
  for (let index = history.days.length - 1; index >= 0; index -= 1) {
    if (history.days[index].is_complete === true) return history.days[index]
  }
  return null
}
