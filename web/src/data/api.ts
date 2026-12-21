import type { HistoryResponse, HotspotsResponse } from './types'

const API_BASE = import.meta.env.VITE_API_BASE ?? ''

export type FetchOptions = {
  hours?: number
  date?: string
  signal?: AbortSignal
}

export async function fetchHotspots({ hours, date, signal }: FetchOptions): Promise<HotspotsResponse> {
  const params = new URLSearchParams()
  if (date) params.set('date', date)
  else params.set('hours', String(hours ?? 24))

  const response = await fetch(`${API_BASE}/api/focos?${params}`, { signal })
  if (!response.ok) {
    const detail = await response.json().catch(() => null)
    throw new Error(detail?.detail ?? `a fonte respondeu ${response.status}`)
  }
  return (await response.json()) as HotspotsResponse
}

export async function fetchHistory(days: number, signal?: AbortSignal): Promise<HistoryResponse> {
  const response = await fetch(`${API_BASE}/api/historico?dias=${days}`, { signal })
  if (!response.ok) throw new Error(`histórico respondeu ${response.status}`)
  const body = (await response.json()) as HistoryResponse
  // Um histórico malformado não pode derrubar a tela: vira "indisponível" no useHistory.
  if (!Array.isArray(body?.days) || !body.days.every(isHistoryDay)) {
    throw new Error('histórico em formato inesperado')
  }
  return body
}

function isHistoryDay(day: unknown): boolean {
  if (typeof day !== 'object' || day === null) return false
  const d = day as Record<string, unknown>
  return (
    typeof d.date === 'string' &&
    /^\d{4}-\d{2}-\d{2}$/.test(d.date) &&
    Number.isInteger(d.total_detections) &&
    (d.total_detections as number) >= 0 &&
    typeof d.is_complete === 'boolean' &&
    typeof d.by_state === 'object' &&
    d.by_state !== null &&
    Object.values(d.by_state).every((value) => Number.isInteger(value))
  )
}
