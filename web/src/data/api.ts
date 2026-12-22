import type { HotspotsResponse } from './types'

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

/** Token público do Mapbox, ou ``null`` se o servidor não tem um. */
export async function fetchMapboxToken(signal?: AbortSignal): Promise<string | null> {
  const response = await fetch(`${API_BASE}/api/config`, { signal })
  if (!response.ok) throw new Error(`configuração respondeu ${response.status}`)
  const body = (await response.json()) as { mapboxToken?: unknown }
  return typeof body.mapboxToken === 'string' ? body.mapboxToken : null
}
