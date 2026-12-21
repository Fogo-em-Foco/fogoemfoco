export type Hotspot = {
  id: number
  frp: number
  state: string
  satellite: string
  confidence: string
  acquiredAt: string
  lon: number
  lat: number
}

export type HotspotsMeta = {
  source: string
  generatedAt: string
  lastDetectionAt: string | null
  totalSource: number
  totalBrazil: number
  isSample: boolean
}

export type HotspotsResponse = {
  meta: HotspotsMeta
  hotspots: Hotspot[]
}

// /api/historico (#9): só dias completos, dia civil de São Paulo, sem coordenadas.
export type HistoryDay = {
  date: string // AAAA-MM-DD
  total_detections: number
  by_state: Record<string, number>
  by_frp_band: Record<string, number>
  is_complete: boolean
}

export type HistoryResponse = {
  meta: {
    source: string
    generated_at: string
    days_requested: number
    last_complete_date: string | null
    available_days: number
  }
  days: HistoryDay[]
}
