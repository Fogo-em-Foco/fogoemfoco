import {
  AttributionControl,
  Map as MapLibreMap,
  setWorkerUrl,
  type ExpressionSpecification,
  type GeoJSONSource,
} from 'maplibre-gl'
import type { FeatureCollection, Point } from 'geojson'
import { FRP_COLOR_EXPRESSION, FRP_RADIUS_EXPRESSION } from '../data/frp'
import type { Hotspot } from '../data/types'

// O Vite não copia o worker do MapLibre sozinho; ele fica em public/.
setWorkerUrl('/maplibre-gl-worker.mjs')

export const BRAZIL_CENTER: [number, number] = [-52, -10]
export const INITIAL_ZOOM = 2.55

const EMPTY: FeatureCollection<Point> = { type: 'FeatureCollection', features: [] }

const hotspotsById = new Map<number, Hotspot>()

export function toFeatureCollection(hotspots: Hotspot[]): FeatureCollection<Point> {
  return {
    type: 'FeatureCollection',
    features: hotspots.map((spot) => ({
      type: 'Feature' as const,
      geometry: { type: 'Point' as const, coordinates: [spot.lon, spot.lat] },
      properties: {
        id: spot.id,
        frp: spot.frp,
        state: spot.state,
        satellite: spot.satellite,
        confidence: spot.confidence,
        acquiredAt: spot.acquiredAt,
      },
    })),
  }
}

export function createGlobe(
  container: HTMLElement,
  getHotspots: () => Hotspot[],
  onHotspotClick?: (spot: Hotspot) => void,
): MapLibreMap {
  const map = new MapLibreMap({
    container,
    style: '/style.json',
    center: BRAZIL_CENTER,
    zoom: INITIAL_ZOOM,
    minZoom: 0.6,
    maxZoom: 10,
    attributionControl: false,
    dragRotate: true,
    pitchWithRotate: false,
  })

  map.touchZoomRotate.enableRotation()
  map.addControl(new AttributionControl({ compact: false }), 'bottom-left')

  map.on('load', () => {
    map.addSource('hotspots', { type: 'geojson', data: toFeatureCollection(getHotspots()) })

    const allHotspots = getHotspots()
    hotspotsById.clear()
    for (const spot of allHotspots) hotspotsById.set(spot.id, spot)

    if (onHotspotClick) {
      map.on('click', 'hotspots-core', (e) => {
        const feature = e.features?.[0]
        if (!feature) return
        const id = typeof feature.properties?.id === 'number' ? feature.properties.id : Number(feature.properties?.id)
        const spot = hotspotsById.get(id)
        if (spot) onHotspotClick(spot)
      })
    }

    map.addLayer({
      id: 'hotspots-glow',
      type: 'circle',
      source: 'hotspots',
      paint: {
        'circle-color': FRP_COLOR_EXPRESSION as unknown as ExpressionSpecification,
        'circle-radius': [
          '*',
          FRP_RADIUS_EXPRESSION as unknown as ExpressionSpecification,
          2.2,
        ],
        'circle-opacity': 0.12,
        'circle-blur': 1,
      },
    })

    map.addLayer({
      id: 'hotspots-core',
      type: 'circle',
      source: 'hotspots',
      paint: {
        'circle-color': FRP_COLOR_EXPRESSION as unknown as ExpressionSpecification,
        'circle-radius': FRP_RADIUS_EXPRESSION as unknown as ExpressionSpecification,
        'circle-opacity': 0.88,
        'circle-stroke-color': '#FFFFFF',
        'circle-stroke-width': 0.6,
      },
    })
  })

  return map
}

export function updateHotspots(map: MapLibreMap, hotspots: Hotspot[]) {
  const source = map.getSource('hotspots') as GeoJSONSource | undefined
  source?.setData(toFeatureCollection(hotspots))
  hotspotsById.clear()
  for (const spot of hotspots) hotspotsById.set(spot.id, spot)
}

export { EMPTY }
