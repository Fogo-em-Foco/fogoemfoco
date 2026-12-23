import type { TracksResponse } from './tracks'
import type { HotspotsResponse } from './types'

const API_BASE = import.meta.env.VITE_API_BASE ?? ''

/** Um dia UTC inteiro ("2026-12-20"). */
export async function fetchHotspots({ date, signal }: { date: string; signal?: AbortSignal }): Promise<HotspotsResponse> {
  const response = await fetch(`${API_BASE}/api/focos?${new URLSearchParams({ date })}`, { signal })
  if (!response.ok) {
    const detail = await response.json().catch(() => null)
    throw new Error(detail?.detail ?? `a fonte respondeu ${response.status}`)
  }
  return (await response.json()) as HotspotsResponse
}

/** Posições dos satélites no dia UTC inteiro. */
export async function fetchTracks(date: string, signal?: AbortSignal): Promise<TracksResponse> {
  const response = await fetch(`${API_BASE}/api/trajetorias?${new URLSearchParams({ date })}`, { signal })
  if (!response.ok) throw new Error(`trajetórias responderam ${response.status}`)
  return (await response.json()) as TracksResponse
}

/** Token público do Mapbox, ou ``null`` se o servidor não tem um. */
export async function fetchMapboxToken(signal?: AbortSignal): Promise<string | null> {
  const response = await fetch(`${API_BASE}/api/config`, { signal })
  if (!response.ok) throw new Error(`configuração respondeu ${response.status}`)
  const body = (await response.json()) as { mapboxToken?: unknown }
  return typeof body.mapboxToken === 'string' ? body.mapboxToken : null
}
