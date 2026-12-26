import { decodeForecast, type Forecast, type ForecastRequest, type ForecastResponse } from './forecast'
import type { TracksResponse } from './tracks'
import type { HotspotsResponse } from './types'
import { decodeWind, type WindField, type WindResponse } from './wind'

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

/** Vento a 10 m numa hora UTC ("2026-12-23T17"). */
export async function fetchWind(time: string, signal?: AbortSignal): Promise<WindField> {
  const response = await fetch(`${API_BASE}/api/vento?${new URLSearchParams({ time })}`, { signal })
  if (!response.ok) throw new Error(`vento respondeu ${response.status}`)
  return decodeWind((await response.json()) as WindResponse)
}

/** Previsão experimental de um dia UTC. */
export async function fetchForecast(asked: ForecastRequest, signal?: AbortSignal): Promise<Forecast> {
  const response = await fetch(`${API_BASE}/api/previsao?${new URLSearchParams({ date: asked.page, ahead: String(asked.ahead) })}`, { signal })
  if (!response.ok) throw new Error(`previsão respondeu ${response.status}`)
  return decodeForecast((await response.json()) as ForecastResponse, asked)
}

/** Token público do Mapbox, ou ``null`` se o servidor não tem um. */
export async function fetchMapboxToken(signal?: AbortSignal): Promise<string | null> {
  const response = await fetch(`${API_BASE}/api/config`, { signal })
  if (!response.ok) throw new Error(`configuração respondeu ${response.status}`)
  const body = (await response.json()) as { mapboxToken?: unknown }
  return typeof body.mapboxToken === 'string' ? body.mapboxToken : null
}
