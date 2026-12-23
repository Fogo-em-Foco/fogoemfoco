import type { Feature, FeatureCollection, Point } from 'geojson'

export type Satellite = 'N20' | 'N21'

// /api/focos (V3): GeoJSON mundial da NASA FIRMS. A fonte não numera as detecções.
export type HotspotProperties = {
  frp: number // MW
  frpBand: number // 0..4, as faixas da legenda
  satellite: Satellite
  dayNight: 'D' | 'N'
  confidence: 'l' | 'n' | 'h'
  acquiredAt: string // UTC
}

export type Hotspot = Feature<Point, HotspotProperties>

/** Nome do país ou território, nos idiomas do site. */
export type CountryName = { en: string; pt: string }

export type Countries = {
  count: number
  /** Detecções fora dos países do mapa simplificado: no mar ou em ilhas pequenas. */
  outside: number
  /** Os cinco com mais detecções. */
  ranking: (CountryName & { total: number })[]
  /** ``null`` também quando duas potências iguais dividem o primeiro lugar em países diferentes. */
  strongest: CountryName | null
  north: { latitude: number; country: CountryName | null }
  south: { latitude: number; country: CountryName | null }
  /** O quadrado de 1 grau com mais detecções. */
  square: { total: number; country: CountryName | null }
}

export type HotspotsMeta = {
  source: string
  generatedAt: string
  lastDetectionAt: string | null
  total: number
  invalid: number
  /** ``null`` sem detecções ou se a contagem por país falhou. */
  countries?: Countries | null
}

export type HotspotsResponse = FeatureCollection<Point, HotspotProperties> & { meta: HotspotsMeta }
