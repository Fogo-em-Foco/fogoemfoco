import mapboxgl, { type ExpressionSpecification, type GeoJSONSource, type Map as MapboxMap } from 'mapbox-gl'
import 'mapbox-gl/dist/mapbox-gl.css'
import type { FeatureCollection, Point } from 'geojson'
import { FRP_COLOR_EXPRESSION, FRP_RADIUS_EXPRESSION } from '../data/frp'
import type { Hotspot } from '../data/types'
import { STRINGS, type Language } from '../i18n/strings'

const INITIAL_CENTER: [number, number] = [-20, 5]
// Numa tela estreita o globo abre menor, para caber inteiro.
const INITIAL_ZOOM = { wide: 1.6, narrow: 0.7 }
const NARROW_PX = 600

// Imagem fixa da NASA (Blue Marble, dezembro de 2004), já na projeção do mapa e servida pelo
// próprio site: nenhuma imagem de satélite é pedida ao Mapbox. Não mostra a Terra de hoje.
const EARTH_IMAGE = '/blue-marble.jpg'
const EARTH_CREDIT_URL =
  'https://science.nasa.gov/earth/earth-observatory/blue-marble-next-generation/base-topography-bathymetry'
const MERCATOR_LIMIT = 85.0511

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
  // Acima das cores de terra e água do mapa, abaixo de ruas, fronteiras e nomes.
  const layers = map.getStyle()?.layers ?? []
  const firstOverlay = layers.find(({ id }) => /^(tunnel|road|admin)-/.test(id))
  map.addLayer(
    {
      id: 'earth',
      type: 'raster',
      source: 'earth',
      paint: {
        // De perto a imagem fica borrada: ela some aos poucos e dá lugar ao mapa escuro.
        'raster-opacity': ['interpolate', ['linear'], ['zoom'], 5, 1, 7.5, 0],
        // Um pouco mais escura: a faixa amarela de FRP sumia sobre a areia do Saara.
        'raster-brightness-max': 0.65,
        'raster-fade-duration': 0,
      },
    },
    firstOverlay?.id,
  )
  // Os cinzas do mapa escuro somem sobre a imagem: nomes e fronteiras ficam claros.
  for (const { id, type } of layers) {
    if (type === 'symbol') {
      map.setPaintProperty(id, 'text-color', '#f4f6fa')
      map.setPaintProperty(id, 'text-halo-color', 'rgba(5, 7, 13, 0.75)')
      map.setPaintProperty(id, 'text-halo-width', 1.2)
    } else if (id.startsWith('admin-')) {
      map.setPaintProperty(id, 'line-color', id.endsWith('-bg') ? 'rgba(5, 7, 13, 0.4)' : 'rgba(255, 255, 255, 0.55)')
    }
  }
}

function toFeatureCollection(hotspots: Hotspot[]): FeatureCollection<Point> {
  return { type: 'FeatureCollection', features: hotspots }
}

type GlobeOptions = {
  container: HTMLElement
  token: string
  language: Language
  getHotspots: () => Hotspot[]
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
    language: options.language,
    locale: {
      'Map.Title': STRINGS[options.language].mapLabel,
      'AttributionControl.ToggleAttribution': STRINGS[options.language].mapCreditsToggle,
      'LogoControl.Title': STRINGS[options.language].mapLogo,
    },
    center: INITIAL_CENTER,
    zoom: options.container.clientWidth < NARROW_PX ? INITIAL_ZOOM.narrow : INITIAL_ZOOM.wide,
    minZoom: 0.4,
    maxZoom: 10,
    pitchWithRotate: false,
    performanceMetricsCollection: false,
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

    // generateId: o id de cada ponto é a posição dele na lista enviada ao mapa.
    map.addSource('hotspots', {
      type: 'geojson',
      data: toFeatureCollection(getHotspots()),
      generateId: true,
      // O crédito da fonte fica junto dos créditos do mapa, mesmo com o painel fechado.
      attribution: `${creditLink('https://firms.modaps.eosdis.nasa.gov/', 'NASA FIRMS')} | ${creditLink(EARTH_CREDIT_URL, 'NASA Blue Marble')}`,
    })

    map.addLayer({
      id: 'hotspots-glow',
      type: 'circle',
      source: 'hotspots',
      paint: {
        'circle-color': FRP_COLOR_EXPRESSION as unknown as ExpressionSpecification,
        'circle-radius': ['*', FRP_RADIUS_EXPRESSION as unknown as ExpressionSpecification, 2.2],
        'circle-opacity': 0.2,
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
        // Contorno escuro: o branco se somava nas áreas densas e apagava a cor da faixa de FRP.
        'circle-stroke-color': '#2a0f05',
        'circle-stroke-opacity': 0.55,
        'circle-stroke-width': 0.5,
      },
    })
  })

  map.on('load', options.onReady)

  map.on('click', 'hotspots-core', (e) => {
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
    }
  })
  map.on('mouseenter', 'hotspots-core', () => {
    map.getCanvas().style.cursor = 'pointer'
  })
  map.on('mouseleave', 'hotspots-core', () => {
    map.getCanvas().style.cursor = ''
  })

  return map
}

export function updateHotspots(map: MapboxMap, hotspots: Hotspot[]) {
  const source = map.getSource('hotspots') as GeoJSONSource | undefined
  source?.setData(toFeatureCollection(hotspots))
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
