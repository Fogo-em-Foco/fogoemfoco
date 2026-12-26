import type { FeatureCollection, MultiPolygon } from 'geojson'
import type { ExpressionSpecification, GeoJSONSource, Map as MapboxMap } from 'mapbox-gl'
import { FORECAST_BANDS, type Forecast } from '../data/forecast'

const ID = 'forecast'
const CREDIT =
  '<a href="https://registry.opendata.aws/noaa-gfs-bdp-pds/" target="_blank" rel="noopener noreferrer">NOAA GFS</a>'

// De longe os pontos cobririam quase todos os hexágonos: com a previsão ligada, só aparecem de perto.
const SPOTS_FROM_ZOOM = 2.8
const SPOTS_FULL_ZOOM = 3.8

/** A opacidade normal de cada parte dos pontos. */
export const SPOT_OPACITY = { glow: 0.2, core: 0.88, stroke: 0.55 }

function fadeSpots(map: MapboxMap, fade: boolean) {
  const opacity = (full: number): number | ExpressionSpecification =>
    fade ? ['interpolate', ['linear'], ['zoom'], SPOTS_FROM_ZOOM, 0, SPOTS_FULL_ZOOM, full] : full
  map.setPaintProperty('hotspots-glow', 'circle-opacity', opacity(SPOT_OPACITY.glow))
  map.setPaintProperty('hotspots-core', 'circle-opacity', opacity(SPOT_OPACITY.core))
  map.setPaintProperty('hotspots-core', 'circle-stroke-opacity', opacity(SPOT_OPACITY.stroke))
}

// Abaixo disto o ponto ainda é quase invisível, e não recebe clique.
const SPOTS_CLICK_ZOOM = 3.1

export const spotsHidden = (map: MapboxMap) => !!map.getSource(ID) && map.getZoom() < SPOTS_CLICK_ZOOM

function draw(bands: NonNullable<Forecast['bands']>): FeatureCollection<MultiPolygon> {
  return {
    type: 'FeatureCollection',
    features: bands.map((hexagons, band) => ({
      type: 'Feature',
      properties: { color: FORECAST_BANDS[band].color },
      geometry: { type: 'MultiPolygon', coordinates: hexagons.map((ring) => [ring]) },
    })),
  }
}

/** Mostra, troca ou (com ``null``) tira os hexágonos da previsão. */
export function showForecast(map: MapboxMap, forecast: Forecast | null) {
  const source = map.getSource(ID) as GeoJSONSource | undefined
  if (!forecast?.bands) {
    if (source) {
      map.removeLayer(ID)
      map.removeSource(ID)
      fadeSpots(map, false)
    }
    return
  }
  if (source) {
    source.setData(draw(forecast.bands))
    return
  }
  map.addSource(ID, { type: 'geojson', data: draw(forecast.bands), attribution: CREDIT, tolerance: 0 })
  // Embaixo do vento, dos nomes, das trajetórias e das detecções.
  const layers = map.getStyle()?.layers ?? []
  const above = layers.find(({ id, type }) => id === 'wind' || type === 'symbol')?.id ?? 'hotspots-glow'
  map.addLayer(
    { id: ID, type: 'fill', source: ID, paint: { 'fill-color': ['get', 'color'], 'fill-opacity': 0.75, 'fill-antialias': false } },
    above,
  )
  fadeSpots(map, true)
}
