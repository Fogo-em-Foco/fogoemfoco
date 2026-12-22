import type { Feature, FeatureCollection, Point } from 'geojson'

// /api/focos (V3): GeoJSON mundial da NASA FIRMS. A fonte não numera as detecções.
export type HotspotProperties = {
  frp: number // MW
  frpBand: number // 0..4, as faixas da legenda
  satellite: 'N20' | 'N21'
  dayNight: 'D' | 'N'
  confidence: 'l' | 'n' | 'h'
  acquiredAt: string // UTC
}

export type Hotspot = Feature<Point, HotspotProperties>

export type HotspotsMeta = {
  source: string
  generatedAt: string
  lastDetectionAt: string | null
  total: number
  invalid: number
}

export type HotspotsResponse = FeatureCollection<Point, HotspotProperties> & { meta: HotspotsMeta }

// /api/historico (#9): dados do SIPAM só do Brasil, congelados desde a V3. Só dias completos, dia civil de São Paulo, sem coordenadas.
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
