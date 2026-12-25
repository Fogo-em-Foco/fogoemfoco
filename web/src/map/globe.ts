import mapboxgl, { type ExpressionSpecification, type GeoJSONSource, type Map as MapboxMap } from 'mapbox-gl'
import 'mapbox-gl/dist/mapbox-gl.css'
import type { FeatureCollection, Point } from 'geojson'
import { SPOT_OPACITY, spotsHidden } from './forecast'
import { FRP_COLOR_EXPRESSION, FRP_RADIUS_EXPRESSION } from '../data/frp'
import type { Hotspot } from '../data/types'
import { STRINGS, type Language } from '../i18n/strings'
import { stopTracks } from './tracks'
import { stopWind } from './wind'

export { showForecast } from './forecast'
export { showTracks } from './tracks'
export { showWind } from './wind'

const INITIAL_CENTER: [number, number] = [-20, 5]
// Numa tela estreita o globo abre menor, para caber inteiro.
const INITIAL_ZOOM = { wide: 1.6, narrow: 0.7 }
const NARROW_PX = 600

// De longe: Blue Marble (dezembro de 2004), servida pelo próprio site e já na projeção do mapa.
const EARTH_IMAGE = '/blue-marble.jpg'
const EARTH_CREDIT_URL =
  'https://science.nasa.gov/earth/earth-observatory/blue-marble-next-generation/base-topography-bathymetry'
const MERCATOR_LIMIT = 85.0511

// De perto: mosaico Landsat de 30 m da NASA (dezembro de 1999 a novembro de 2000), em pedaços
// fixos. A data vai na URL: não é imagem ao vivo nem mostra a Terra de hoje.
const CLOSE_TILES =
  'https://gibs.earthdata.nasa.gov/wmts/epsg3857/best/Landsat_WELD_CorrectedReflectance_TrueColor_Global_Annual/default/1999-12-01/GoogleMapsCompatible_Level12/{z}/{y}/{x}.jpeg'
const CLOSE_CREDIT_URL = 'https://nasa-gibs.github.io/gibs-api-docs/'
// Abaixo do primeiro zoom nada é pedido à NASA; no segundo, a imagem de perto já cobre a outra.
const CLOSE_FROM_ZOOM = 3.5
const CLOSE_FULL_ZOOM = 5
const MAX_ZOOM = 13
// Mais escuras que o original: a faixa amarela de FRP sumia sobre areia e cidade.
const IMAGE_BRIGHTNESS = 0.65

// Precisão de ~40 m no equador, bem abaixo do pixel de 375 m do satélite.
const POINT_TILES_MAX_ZOOM = 7

// Zoom de cidade: ao clicar numa detecção, o globo chega pelo menos até aqui.
const SPOT_ZOOM = 9
// Largura do cartão de detalhe com as margens, e o espaço mínimo para o ponto caber ao lado dele.
const DETAIL_PX = 356
const BESIDE_DETAIL_PX = 600

// Quem pede menos movimento ao sistema vê transições curtas, e não saltos: o autor pediu que sempre haja alguma.
// O painel usa a mesma duração e curva do CSS (--panel-ms).
const FLIGHT_MS = { full: 3200, reduced: 1200 }
const PANEL_MS = { full: 520, reduced: 220 }
const easeInOut = (t: number) => (t < 0.5 ? 2 * t * t : 1 - 2 * (1 - t) * (1 - t))

/** ``essential``: sem ele, o Mapbox trocaria a animação por um salto com movimento reduzido. */
function motion(ms: { full: number; reduced: number }) {
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  return { duration: reduced ? ms.reduced : ms.full, easing: easeInOut, essential: true }
}

const creditLink = (url: string, name: string) =>
  `<a href="${url}" target="_blank" rel="noopener noreferrer">${name}</a>`

function addEarthImage(map: MapboxMap) {
  map.addSource('earth', {
    type: 'image',
    url: EARTH_IMAGE,
    coordinates: [
      [-180, MERCATOR_LIMIT],
      [180, MERCATOR_LIMIT],
      [180, -MERCATOR_LIMIT],
      [-180, -MERCATOR_LIMIT],
    ],
  })
  map.addSource('earth-close', {
    type: 'raster',
    tiles: [CLOSE_TILES],
    tileSize: 256,
    maxzoom: 12,
    // Sem a Antártida, que o mosaico não cobre: lá continua a Blue Marble.
    bounds: [-180, -60, 180, 83],
    attribution: creditLink(CLOSE_CREDIT_URL, 'NASA GIBS, Landsat 2000'),
  })
  // Acima das cores de terra e água do mapa, abaixo de ruas, fronteiras e nomes.
  const layers = map.getStyle()?.layers ?? []
  const firstOverlay = layers.find(({ id }) => /^(tunnel|road|admin)-/.test(id))?.id
  const fadeIn: ExpressionSpecification = ['interpolate', ['linear'], ['zoom'], CLOSE_FROM_ZOOM, 0, CLOSE_FULL_ZOOM, 1]
  map.addLayer(
    {
      id: 'earth',
      type: 'raster',
      source: 'earth',
      paint: { 'raster-brightness-max': IMAGE_BRIGHTNESS, 'raster-fade-duration': 0 },
    },
    firstOverlay,
  )
  map.addLayer(
    {
      id: 'earth-close',
      type: 'raster',
      source: 'earth-close',
      minzoom: CLOSE_FROM_ZOOM,
      paint: { 'raster-brightness-max': IMAGE_BRIGHTNESS, 'raster-opacity': fadeIn },
    },
    firstOverlay,
  )
  // O mosaico é preto em mar aberto e termina em degraus na costa: a água do mapa os cobre.
  map.addLayer(
    {
      id: 'earth-water',
      type: 'fill',
      source: 'composite',
      'source-layer': 'water',
      minzoom: CLOSE_FROM_ZOOM,
      paint: { 'fill-color': '#0b1f42', 'fill-opacity': fadeIn },
    },
    firstOverlay,
  )
  // Os cinzas do mapa escuro somem sobre a imagem: nomes e fronteiras ficam claros.
  for (const { id, type } of layers) {
    if (type === 'symbol') {
      map.setPaintProperty(id, 'text-color', '#f4f6fa')
      map.setPaintProperty(id, 'text-halo-color', 'rgba(5, 7, 13, 0.75)')
      map.setPaintProperty(id, 'text-halo-width', 1.2)
      if (id === 'state-label') map.setPaintProperty(id, 'text-opacity', 0.95)
    } else if (type === 'line' && /^(tunnel|road|bridge)-/.test(id)) {
      map.setPaintProperty(id, 'line-color', 'rgba(255, 255, 255, 0.4)')
    } else if (id.startsWith('admin-')) {
      map.setPaintProperty(id, 'line-color', id.endsWith('-bg') ? 'rgba(5, 7, 13, 0.4)' : 'rgba(255, 255, 255, 0.55)')
    }
  }
}

// De perto os pontos dobram de tamanho, todos na mesma proporção: a legenda continua valendo.
const POINT_RADIUS = FRP_RADIUS_EXPRESSION as unknown as ExpressionSpecification
const pointRadius = (scale: number): ExpressionSpecification => [
  'interpolate',
  ['linear'],
  ['zoom'],
  5,
  ['*', POINT_RADIUS, scale],
  10,
  ['*', POINT_RADIUS, scale * 2],
]

function toFeatureCollection(hotspots: Hotspot[]): FeatureCollection<Point> {
  return { type: 'FeatureCollection', features: hotspots }
}

type GlobeOptions = {
  container: HTMLElement
  token: string
  language: Language
  getHotspots: () => Hotspot[]
  getSpotsOn: () => boolean
  /** Pixels que o menu cobre à esquerda. */
  coveredLeft: number
  onSelect: (spot: Hotspot) => void
  onReady: () => void
  onFailure: () => void
}

export function createGlobe(options: GlobeOptions): MapboxMap {
  const { getHotspots } = options
  const map = new mapboxgl.Map({
    container: options.container,
    accessToken: options.token,
    style: 'mapbox://styles/mapbox/dark-v11',
    projection: 'globe',
    // No celular o CSS o leva para baixo: em cima fica o total do dia.
    logoPosition: 'top-right',
    language: options.language,
    locale: {
      'Map.Title': STRINGS[options.language].mapLabel,
      'AttributionControl.ToggleAttribution': STRINGS[options.language].mapCreditsToggle,
      'LogoControl.Title': STRINGS[options.language].mapLogo,
    },
    center: INITIAL_CENTER,
    zoom: initialZoom(options.container),
    minZoom: 0.4,
    maxZoom: MAX_ZOOM,
    pitchWithRotate: false,
    performanceMetricsCollection: false,
  })

  coveredLeft.set(map, options.coveredLeft)
  map.setPadding({ left: options.coveredLeft })
  keepCoveredLeft(map)
  map.on('remove', () => {
    stopTracks(map)
    stopWind(map)
  })

  let styleLoaded = false
  map.on('error', (event) => {
    // Sem repetir a URL do pedido no console: ela leva o token.
    const status = (event.error as { status?: number } | undefined)?.status
    console.warn('Mapbox:', status ?? event.error?.name ?? 'erro')
    // Sem o estilo (token, cota, rede) não há globo; depois dele, um ícone ou bloco do mapa
    // que falha não o derruba.
    if (!styleLoaded) options.onFailure()
  })

  map.on('style.load', () => {
    styleLoaded = true
    map.setFog({
      color: '#9db8d9',
      'high-color': '#245cdf',
      'space-color': '#05070d',
      'horizon-blend': 0.02,
      'star-intensity': 0.6,
    })

    addEarthImage(map)

    const visibility = options.getSpotsOn() ? 'visible' : 'none'
    // generateId: o id de cada ponto é a posição dele na lista enviada ao mapa.
    map.addSource('hotspots', {
      type: 'geojson',
      data: toFeatureCollection(getHotspots()),
      generateId: true,
      // Acima deste zoom os blocos de pontos são reaproveitados: no voo eles sumiam até ser refeitos.
      maxzoom: POINT_TILES_MAX_ZOOM,
    })
    // Os créditos ficam junto dos do mapa, mesmo com o painel fechado. O Mapbox só credita fontes em
    // uso, e os pontos podem ser desligados: esta fonte é vazia e existe pelo crédito.
    map.addSource('credits', {
      type: 'geojson',
      data: toFeatureCollection([]),
      attribution: `${creditLink('https://firms.modaps.eosdis.nasa.gov/', 'NASA FIRMS')} | ${creditLink(EARTH_CREDIT_URL, 'NASA Blue Marble')}`,
    })
    map.addLayer({ id: 'credits', type: 'circle', source: 'credits' })

    map.addLayer({
      id: 'hotspots-glow',
      type: 'circle',
      source: 'hotspots',
      layout: { visibility },
      paint: {
        'circle-color': FRP_COLOR_EXPRESSION as unknown as ExpressionSpecification,
        'circle-radius': pointRadius(2.2),
        'circle-opacity': SPOT_OPACITY.glow,
        'circle-blur': 1,
      },
    })
    map.addLayer({
      id: 'hotspots-core',
      type: 'circle',
      source: 'hotspots',
      layout: { visibility },
      paint: {
        'circle-color': FRP_COLOR_EXPRESSION as unknown as ExpressionSpecification,
        'circle-radius': pointRadius(1),
        'circle-opacity': SPOT_OPACITY.core,
        // Contorno escuro: o branco se somava nas áreas densas e apagava a cor da faixa de FRP.
        'circle-stroke-color': '#2a0f05',
        'circle-stroke-opacity': SPOT_OPACITY.stroke,
        'circle-stroke-width': 0.5,
      },
    })
  })

  map.on('load', options.onReady)

  map.on('click', 'hotspots-core', (e) => {
    if (spotsHidden(map)) return
    const feature = e.features?.[0]
    const spot = typeof feature?.id === 'number' ? getHotspots()[feature.id] : undefined
    // Numa atualização, a lista nova chega antes de o mapa redesenhar: a posição só
    // vale se o ponto desenhado ainda for o mesmo.
    if (
      spot &&
      spot.properties.acquiredAt === feature?.properties?.acquiredAt &&
      spot.properties.frp === feature.properties.frp &&
      spot.properties.satellite === feature.properties.satellite
    ) {
      options.onSelect(spot)
      flyToSpot(map, spot)
    }
  })
  map.on('mouseenter', 'hotspots-core', () => {
    if (!spotsHidden(map)) map.getCanvas().style.cursor = 'pointer'
  })
  map.on('mouseleave', 'hotspots-core', () => {
    map.getCanvas().style.cursor = ''
  })

  return map
}

// Quanto o menu cobre de cada mapa, mesmo que o deslize até lá ainda não tenha terminado.
const coveredLeft = new WeakMap<MapboxMap, number>()

function slideToCoveredLeft(map: MapboxMap) {
  map.easeTo({ padding: { left: coveredLeft.get(map) ?? 0 }, ...motion(PANEL_MS) })
}

/** Zoom, arraste ou voo cancelam o deslize no meio: quando o mapa para, ele é retomado. */
function keepCoveredLeft(map: MapboxMap) {
  let timer: number | undefined
  map.on('moveend', () => {
    // Um voo novo também dispara moveend ao interromper o movimento anterior: só vale parado de fato.
    window.clearTimeout(timer)
    timer = window.setTimeout(() => {
      const off = Math.abs((map.getPadding().left ?? 0) - (coveredLeft.get(map) ?? 0))
      if (off > 0.5 && !map.isMoving()) slideToCoveredLeft(map)
    })
  })
  map.on('remove', () => window.clearTimeout(timer))
}

/** Aproxima até a detecção, sem afastar quem já está mais perto, e a deixa fora do cartão de detalhe. */
function flyToSpot(map: MapboxMap, spot: Hotspot) {
  const { clientWidth, clientHeight } = map.getContainer()
  const left = coveredLeft.get(map) ?? 0
  const offset: [number, number] =
    clientWidth - left >= BESIDE_DETAIL_PX
      ? [-DETAIL_PX / 2, 0]
      : // Sem espaço ao lado: o cartão fica embaixo no celular e em cima na janela estreita.
        [0, clientHeight * (left > 0 ? 0.3 : -0.25)]
  map.flyTo({
    center: spot.geometry.coordinates as [number, number],
    zoom: Math.max(map.getZoom(), SPOT_ZOOM),
    padding: { left },
    offset,
    ...motion(FLIGHT_MS),
  })
}

const initialZoom = (container: HTMLElement) =>
  container.clientWidth < NARROW_PX ? INITIAL_ZOOM.narrow : INITIAL_ZOOM.wide

/** Voa de volta para o globo inteiro, como na abertura da página. */
export function flyToDefaultView(map: MapboxMap) {
  map.flyTo({
    center: INITIAL_CENTER,
    zoom: initialZoom(map.getContainer()),
    bearing: 0,
    pitch: 0,
    padding: { left: coveredLeft.get(map) ?? 0 },
    ...motion(FLIGHT_MS),
  })
}

/** Desloca o centro do globo com o menu. O mapa não muda de tamanho: nada é redesenhado do zero. */
export function setCoveredLeft(map: MapboxMap, left: number) {
  coveredLeft.set(map, left)
  // Durante um voo ou um arraste, espera: keepCoveredLeft desloca o globo quando ele parar.
  if (!map.isMoving()) slideToCoveredLeft(map)
}

export function updateHotspots(map: MapboxMap, hotspots: Hotspot[]) {
  const source = map.getSource('hotspots') as GeoJSONSource | undefined
  source?.setData(toFeatureCollection(hotspots))
}

/** Liga ou desliga os pontos. Desligados, também não recebem clique. */
export function showSpots(map: MapboxMap, on: boolean) {
  for (const id of ['hotspots-glow', 'hotspots-core']) map.setLayoutProperty(id, 'visibility', on ? 'visible' : 'none')
}

export function setGlobeLanguage(map: MapboxMap, language: Language) {
  map.setLanguage(language)
  // A opção locale só vale na criação do mapa: numa troca de idioma, os rótulos do leitor de
  // tela são atualizados aqui, sem recriar o mapa.
  map.getCanvas().setAttribute('aria-label', STRINGS[language].mapLabel)
  map.getContainer().querySelector('.mapboxgl-ctrl-logo')?.setAttribute('aria-label', STRINGS[language].mapLogo)
  const credits = map.getContainer().querySelector('.mapboxgl-ctrl-attrib-button')
  credits?.setAttribute('aria-label', STRINGS[language].mapCreditsToggle)
  // O mesmo texto é a dica que aparece com o mouse.
  credits?.querySelector('.mapboxgl-ctrl-icon')?.setAttribute('title', STRINGS[language].mapCreditsToggle)
}
