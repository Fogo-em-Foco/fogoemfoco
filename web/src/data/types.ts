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
