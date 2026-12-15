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
