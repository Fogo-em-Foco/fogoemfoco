import type { GeoJSONSource, Map as MapboxMap } from 'mapbox-gl'
import type { Feature, FeatureCollection, LineString, Point } from 'geojson'
import { startOf, shiftDay } from '../data/day'
import { ORBIT_MS, pathBetween, positionAt, TRACK_COLORS } from '../data/tracks'
import type { Satellite } from '../data/types'
import type { TracksView } from '../data/useTracks'

const SOURCE = 'tracks'
const CREDIT = '<a href="https://celestrak.org/" target="_blank" rel="noopener noreferrer">CelesTrak</a>'

// De longe, o satélite anda menos de um pixel por segundo; de perto, dezenas.
const STEP_MS = { far: 1000, near: 100 }
const NEAR_ZOOM = 4

const timers = new WeakMap<MapboxMap, number>()

function draw({ tracks, live }: TracksView, now: number): FeatureCollection {
  const midnight = startOf(tracks.date)
  const [from, to] = live ? [now - ORBIT_MS, now] : [midnight, startOf(shiftDay(tracks.date, 1))]
  const features: Feature<LineString | Point>[] = []
  for (const satellite of Object.keys(TRACK_COLORS) as Satellite[]) {
    const properties = { color: TRACK_COLORS[satellite], live }
    for (const coordinates of pathBetween(tracks, satellite, from, to)) {
      features.push({ type: 'Feature', properties, geometry: { type: 'LineString', coordinates } })
    }
    if (live) {
      const coordinates = positionAt(tracks, satellite, now)
      features.push({ type: 'Feature', properties, geometry: { type: 'Point', coordinates } })
    }
  }
  return { type: 'FeatureCollection', features }
}

function addLayers(map: MapboxMap, data: FeatureCollection) {
  // O crédito aparece com a fonte de dados e some com ela.
  map.addSource(SOURCE, { type: 'geojson', data, attribution: CREDIT })
  map.addLayer(
    {
      id: 'tracks-line',
      type: 'line',
      source: SOURCE,
      filter: ['==', ['geometry-type'], 'LineString'],
      layout: { 'line-cap': 'round', 'line-join': 'round' },
      paint: {
        'line-color': ['get', 'color'],
        'line-width': ['case', ['get', 'live'], 2, 1.2],
        'line-opacity': ['case', ['get', 'live'], 0.9, 0.5],
      },
    },
    // Atrás das detecções.
    'hotspots-glow',
  )
  map.addLayer({
    id: 'tracks-satellite',
    type: 'circle',
    source: SOURCE,
    filter: ['==', ['geometry-type'], 'Point'],
    paint: {
      'circle-radius': 6,
      'circle-color': ['get', 'color'],
      'circle-stroke-color': '#fff',
      'circle-stroke-width': 2,
    },
  })
}

/** Mostra, troca ou (com ``null``) tira as trajetórias. Ao vivo, o relógio da página move linha e
    satélite juntos, na mesma atualização, sem pedir nada à rede. */
export function showTracks(map: MapboxMap, view: TracksView | null) {
  window.clearTimeout(timers.get(map))
  const source = map.getSource(SOURCE) as GeoJSONSource | undefined
  if (!view) {
    if (!source) return
    map.removeLayer('tracks-satellite')
    map.removeLayer('tracks-line')
    map.removeSource(SOURCE)
    return
  }
  const data = draw(view, Date.now())
  if (source) source.setData(data)
  else addLayers(map, data)
  if (!view.live) return

  const next = () => {
    timers.set(
      map,
      window.setTimeout(
        () => {
          const current = map.getSource(SOURCE) as GeoJSONSource | undefined
          current?.setData(draw(view, Date.now()))
          next()
        },
        map.getZoom() < NEAR_ZOOM ? STEP_MS.far : STEP_MS.near,
      ),
    )
  }
  next()
}

export function stopTracks(map: MapboxMap) {
  window.clearTimeout(timers.get(map))
}
