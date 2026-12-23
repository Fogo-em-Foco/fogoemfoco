import mapboxgl, { type GeoJSONSource, type Map as MapboxMap, type Marker } from 'mapbox-gl'
import type { Feature, FeatureCollection, LineString } from 'geojson'
import { startOf, shiftDay } from '../data/day'
import { ORBIT_MS, pathBetween, positionAt, TRACK_COLORS, type TracksResponse } from '../data/tracks'
import type { Satellite } from '../data/types'
import type { TracksView } from '../data/useTracks'

const SOURCE = 'tracks'
const CREDIT = '<a href="https://celestrak.org/" target="_blank" rel="noopener noreferrer">CelesTrak</a>'

// De longe, o satélite anda menos de um pixel por segundo; de perto, dezenas.
const STEP_MS = { far: 1000, near: 100 }
const NEAR_ZOOM = 4

const SATELLITES = Object.keys(TRACK_COLORS) as Satellite[]

/** Corpo, dois painéis solares e antena. O contorno escuro separa o ícone de nuvem, areia e gelo. */
const icon = (color: string) => `
<svg viewBox="0 0 32 32" width="32" height="32" aria-hidden="true">
  <g transform="rotate(-45 16 16)" fill="${color}" stroke="#0a1020" stroke-width="1.3" stroke-linejoin="round">
    <path d="M9.5 15h13v2h-13z"/>
    <path d="M.8 11.5h9v9h-9zM22.2 11.5h9v9h-9z"/>
    <path d="M3.8 11.5v9M6.8 11.5v9M25.2 11.5v9M28.2 11.5v9" stroke-width="1"/>
    <rect x="12" y="9" width="8" height="13" rx="1.5"/>
    <path d="M12 27a4 4 0 0 1 8 0z"/>
  </g>
</svg>`

type Live = { timer: number; markers: Map<Satellite, Marker> }
const live = new WeakMap<MapboxMap, Live>()

/** Ícones em HTML, e não numa camada do mapa: nítidos em qualquer zoom e sem o esmaecer que o
    Mapbox aplica a símbolos que mudam de lugar. Atrás do globo, o Mapbox os esconde. */
function placeSatellites(map: MapboxMap, markers: Live['markers'], tracks: TracksResponse, now: number) {
  for (const satellite of SATELLITES) {
    const position = positionAt(tracks, satellite, now)
    const marker = markers.get(satellite)
    if (marker) {
      marker.setLngLat(position)
      continue
    }
    const element = document.createElement('div')
    element.className = 'satellite'
    // Sem isto, leitores de tela ouviriam "Map marker", rótulo em inglês que o Mapbox acrescenta.
    element.setAttribute('aria-hidden', 'true')
    element.innerHTML = icon(TRACK_COLORS[satellite])
    markers.set(satellite, new mapboxgl.Marker({ element }).setLngLat(position).addTo(map))
  }
}

function draw({ data: tracks, live }: TracksView, now: number): FeatureCollection<LineString> {
  const midnight = startOf(tracks.date)
  const [from, to] = live ? [now - ORBIT_MS, now] : [midnight, startOf(shiftDay(tracks.date, 1))]
  const features: Feature<LineString>[] = []
  for (const satellite of SATELLITES) {
    const properties = { color: TRACK_COLORS[satellite], live }
    for (const coordinates of pathBetween(tracks, satellite, from, to)) {
      features.push({ type: 'Feature', properties, geometry: { type: 'LineString', coordinates } })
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
}

/** Mostra, troca ou (com ``null``) tira as trajetórias. Ao vivo, o relógio da página move linha e
    satélite no mesmo passo, sem pedir nada à rede. */
export function showTracks(map: MapboxMap, view: TracksView | null) {
  const previous = live.get(map)
  window.clearTimeout(previous?.timer)
  if (!view?.live) {
    previous?.markers.forEach((marker) => marker.remove())
    live.delete(map)
  }
  const source = map.getSource(SOURCE) as GeoJSONSource | undefined
  if (!view) {
    if (!source) return
    map.removeLayer('tracks-line')
    map.removeSource(SOURCE)
    return
  }
  const start = Date.now()
  if (source) source.setData(draw(view, start))
  else addLayers(map, draw(view, start))
  if (!view.live) return

  const state: Live = { timer: 0, markers: previous?.markers ?? new Map() }
  live.set(map, state)
  placeSatellites(map, state.markers, view.data, start)
  const next = () => {
    state.timer = window.setTimeout(
      () => {
        const now = Date.now()
        const current = map.getSource(SOURCE) as GeoJSONSource | undefined
        current?.setData(draw(view, now))
        placeSatellites(map, state.markers, view.data, now)
        next()
      },
      map.getZoom() < NEAR_ZOOM ? STEP_MS.far : STEP_MS.near,
    )
  }
  next()
}

export function stopTracks(map: MapboxMap) {
  window.clearTimeout(live.get(map)?.timer)
}
