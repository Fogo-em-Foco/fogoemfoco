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

function toFeatureCollection(hotspots: Hotspot[]): FeatureCollection<Point> {
  return { type: 'FeatureCollection', features: hotspots }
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
    // generateId: o id de cada ponto é a posição dele na lista enviada ao mapa.
    map.addSource('hotspots', { type: 'geojson', data: toFeatureCollection(getHotspots()), generateId: true })

    if (onHotspotClick) {
      map.on('click', 'hotspots-core', (e) => {
        const feature = e.features?.[0]
        const spot = typeof feature?.id === 'number' ? getHotspots()[feature.id] : undefined
        // Numa atualização, a lista nova chega antes de o mapa redesenhar: a posição só
        // vale se o ponto desenhado ainda for o mesmo.
        if (
          spot &&
          spot.properties.acquiredAt === feature?.properties.acquiredAt &&
          spot.properties.frp === feature.properties.frp &&
          spot.properties.satellite === feature.properties.satellite
        ) {
          onHotspotClick(spot)
        }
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
}
