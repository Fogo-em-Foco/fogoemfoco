// @vitest-environment jsdom
import { act, Fragment, StrictMode } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import App from './App'
import { daysBetween, shiftDay } from './data/day'
import { LanguageProvider } from './i18n/LanguageProvider'
import { navigate } from './navigation'
import { applySavedTheme } from './ui/theme'

// Cada `new Map` conta na cota do Mapbox: estes testes contam quantas vezes isso acontece.
const { maps } = vi.hoisted(() => ({ maps: [] as FakeMap[] }))

type Handler = (event: unknown) => void
type FakeMap = {
  updateImage: ReturnType<typeof vi.fn>
  layers: { id: string; type: string; minzoom?: number; layout?: { visibility?: string }; paint: Record<string, unknown> }[]
  emit: (type: string, event?: unknown) => void
  removed: boolean
  padding: { left: number }
  zoom: number
  zooming: boolean
  interrupt: boolean
  easeTo: ReturnType<typeof vi.fn>
  setData: ReturnType<typeof vi.fn>
  flyTo: ReturnType<typeof vi.fn>
  markers: FakeMarkerShape[]
  hiddenLayers: Set<string>
  forecast: { data: ForecastData; setData: ReturnType<typeof vi.fn> } | null
  tracks: { data: TrackData; attribution: string; setData: ReturnType<typeof vi.fn> } | null
}
type ForecastData = { features: { properties: { color: string }; geometry: { coordinates: number[][][][] } }[] }
type FakeMarkerShape = { position: [number, number]; element: HTMLElement }
type TrackData = { features: { properties: { live: boolean }; geometry: { type: string; coordinates: number[] } }[] }

vi.mock('mapbox-gl', () => {
  class FakeMapbox {
    handlers = new Map<string, Handler[]>()
    canvas = document.createElement('canvas')
    credits = document.createElement('button')
    removed = false
    layers: FakeMap['layers'] = [
      { id: 'water', type: 'fill', paint: {} },
      { id: 'road-simple', type: 'line', paint: {} },
      { id: 'admin-0-boundary', type: 'line', paint: {} },
      { id: 'country-label', type: 'symbol', paint: {} },
    ]
    setData = vi.fn()
    updateImage = vi.fn()
    flyTo = vi.fn()
    padding = { left: 0 }
    zoom = 1.6
    zooming = false
    interrupt = false
    container: HTMLElement
    constructor(options: { container: HTMLElement; locale: Record<string, string> }) {
      this.container = options.container
      this.canvas.setAttribute('aria-label', options.locale['Map.Title'])
      this.credits.className = 'mapboxgl-ctrl-attrib-button'
      this.credits.setAttribute('aria-label', options.locale['AttributionControl.ToggleAttribution'])
      const icon = document.createElement('span')
      icon.className = 'mapboxgl-ctrl-icon'
      icon.title = options.locale['AttributionControl.ToggleAttribution']
      this.credits.append(icon)
      const logo = document.createElement('a')
      logo.className = 'mapboxgl-ctrl-logo'
      logo.setAttribute('aria-label', options.locale['LogoControl.Title'])
      this.container.append(this.canvas, this.credits, logo)
      maps.push(this)
    }
    on(type: string, ...rest: unknown[]) {
      this.handlers.set(type, [...(this.handlers.get(type) ?? []), rest[rest.length - 1] as Handler])
    }
    emit(type: string, event: unknown = {}) {
      for (const handler of this.handlers.get(type) ?? []) handler(event)
    }
    tracks: FakeMap['tracks'] = null
    markers: FakeMap['markers'] = []
    forecast: FakeMap['forecast'] = null
    getSource(id: string) {
      if (id === 'forecast') return this.forecast
      if (id === 'wind-speed') return { updateImage: this.updateImage }
      return id === 'tracks' ? this.tracks : { setData: this.setData }
    }
    removeSource(id: string) {
      if (id === 'forecast') this.forecast = null
      if (id === 'tracks') this.tracks = null
    }
    getLayer(id: string) {
      return this.layers.find((layer) => layer.id === id)
    }
    removeLayer(id: string) {
      this.layers = this.layers.filter((layer) => layer.id !== id)
    }
    getCanvas() {
      return this.canvas
    }
    getContainer() {
      return this.container
    }
    remove() {
      this.removed = true
    }
    setFog() {}
    setPadding(padding: { left: number }) {
      this.padding = padding
    }
    getPadding() {
      return this.padding
    }
    getZoom() {
      return this.zoom
    }
    isMoving() {
      return this.zooming
    }
    easeTo = vi.fn(({ padding }: { padding: { left: number } }) => {
      // Interrompido: parou no meio do caminho.
      this.padding = this.interrupt ? { left: 168 } : padding
    })
    addSource(id: string, source: { data: TrackData; attribution: string }) {
      if (id === 'forecast') this.forecast = { data: source.data as unknown as ForecastData, setData: vi.fn() }
      if (id === 'tracks') this.tracks = { ...source, setData: vi.fn() }
    }
    addLayer(layer: FakeMap['layers'][number], before?: string) {
      if (layer.layout?.visibility === 'none') this.hiddenLayers.add(layer.id)
      const index = this.layers.findIndex(({ id }) => id === before)
      this.layers.splice(index < 0 ? this.layers.length : index, 0, layer)
    }
    hiddenLayers = new Set<string>()
    setLayoutProperty(id: string, _name: string, value: string) {
      if (value === 'none') this.hiddenLayers.add(id)
      else this.hiddenLayers.delete(id)
    }
    setPaintProperty(id: string, name: string, value: unknown) {
      this.layers.find((layer) => layer.id === id)!.paint[name] = value
    }
    getStyle() {
      return { layers: [...this.layers] }
    }
    setLanguage() {}
    resize() {}
    triggerRepaint() {}
  }
  class FakeMarker {
    position: [number, number] = [0, 0]
    element: HTMLElement
    constructor({ element }: { element: HTMLElement }) {
      this.element = element
    }
    setLngLat(position: [number, number]) {
      this.position = position
      return this
    }
    addTo(map: FakeMap) {
      map.markers.push(this)
      return this
    }
    remove() {
      for (const map of maps) map.markers = map.markers.filter((marker) => marker !== this)
    }
  }
  return { default: { Map: FakeMapbox, Marker: FakeMarker } }
})

const REFRESH_MS = 10 * 60_000
let root: Root
// Sem painel, só a fileira de ícones cobre o globo.
const MENU_ONLY = 80
const NOW = '2026-12-23T04:25:00Z'
let failing = false
let lastDetectionAt: string | null = null
let tracksFailing = false
let windFailing = false
let forecastFailing = false
// O último dia de dados de cada execução do job: cada uma prevê de dois a quatro dias depois dele.
let forecastRuns: string[] = []
let requests: string[]
let features: unknown[]
let countries: unknown = null

function respond(url: string) {
  requests.push(url)
  if (failing && url.includes('/api/focos')) return Promise.resolve(new Response('{}', { status: 503 }))
  if (url.includes('/api/trajetorias')) {
    if (tracksFailing) return Promise.resolve(new Response('{}', { status: 503 }))
    const date = url.split('date=')[1]
    const track = Array.from({ length: 1561 }, (_, minute) => [((minute * 3.5) % 360) - 180, 0])
    const start = new Date(Date.parse(`${date}T00:00:00Z`) - 105 * 60_000).toISOString()
    return Promise.resolve(new Response(JSON.stringify({ date, start, stepSeconds: 60, tracks: { N20: track, N21: track } })))
  }
  if (url.includes('/api/vento')) {
    if (windFailing) return Promise.resolve(new Response('{}', { status: 503 }))
    const time = `${decodeURIComponent(url.split('time=')[1])}:00:00Z`
    return Promise.resolve(new Response(JSON.stringify({ time, step: 0.7, wind: btoa('\x05'.repeat(2 * 360 * 181)) })))
  }
  if (url.includes('/api/previsao')) {
    if (forecastFailing) return Promise.resolve(new Response('{}', { status: 503 }))
    const asked = new URL(url, 'http://localhost').searchParams
    const page = asked.get('date')!
    const date = shiftDay(page, Number(asked.get('ahead')))
    // Como na API: a mais nova que já existia no dia da página e alcança o dia pedido.
    const run = forecastRuns.filter((last) => last < page && daysBetween(last, date) <= 4).sort().at(-1)
    if (!run) return Promise.resolve(new Response(JSON.stringify({ date, weatherRun: null, bands: null })))
    // Dois hexágonos na primeira faixa e um na última, como diferenças para o canto anterior.
    const hexagon = [10_000, 5_000, 200, 100, 0, 200, -200, 100, -200, -100, 0, -200]
    const next = [1_200, -100, ...hexagon.slice(2)]
    return Promise.resolve(new Response(JSON.stringify({ date, weatherRun: `${run}T18:00:00Z`, bands: [[...hexagon, ...next], [], [], hexagon] })))
  }
  const body = url.includes('/api/config')
    ? { mapboxToken: 'pk.test' }
    : { type: 'FeatureCollection', meta: { generatedAt: NOW, lastDetectionAt, total: features.length, invalid: 0, countries }, features }
  return Promise.resolve(new Response(JSON.stringify(body)))
}

async function settle() {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(50)
    await vi.dynamicImportSettled()
    await vi.advanceTimersByTimeAsync(50)
  })
}

async function click(selector: string) {
  await act(async () => document.querySelector<HTMLElement>(selector)!.click())
  await settle()
}

/** O painel aberto; o que está saindo da tela não conta. */
const openPanel = () => document.querySelector('.panel:not([inert])')

/** O globo desliza depois que o painel entra ou sai. */
async function globeSlides() {
  await act(async () => vi.advanceTimersByTimeAsync(250))
  await settle()
}

/** Abre o painel de um ícone; se já está aberto, não faz nada. */
async function show(id: string) {
  if (!document.querySelector(`.menu [data-panel="${id}"][aria-expanded="true"]`)) await click(`.menu [data-panel="${id}"]`)
}

/** Liga ou desliga uma camada pelo painel dela. */
async function toggle(id: 'satellites' | 'wind' | 'forecast') {
  await show(id)
  await click('.panel .switch')
}

const label = (selector: string) => document.querySelector(selector)?.getAttribute('aria-label')

async function open(path: string, strict = true) {
  window.history.replaceState(null, '', path)
  document.body.innerHTML = '<div id="root"></div>'
  root = createRoot(document.getElementById('root')!)
  // StrictMode monta tudo duas vezes em desenvolvimento: é o pior caso para criar mapas a mais.
  const Mode = strict ? StrictMode : Fragment
  await act(async () =>
    root.render(
      <Mode>
        <LanguageProvider>
          <App />
        </LanguageProvider>
      </Mode>,
    ),
  )
  await settle()
}

beforeEach(() => {
  vi.useFakeTimers()
  vi.setSystemTime(new Date(NOW))
  failing = false
  windFailing = false
  forecastFailing = false
  forecastRuns = []
  tracksFailing = false
  lastDetectionAt = null
  countries = null
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  vi.stubGlobal('fetch', vi.fn((url: string) => respond(String(url))))
  vi.stubGlobal('ResizeObserver', class { observe() {} disconnect() {} })
  vi.stubGlobal('matchMedia', () => ({ matches: false, addEventListener() {}, removeEventListener() {} }))
  vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({
    getExtension: () => null,
    createImageData: (width: number, height: number) => ({ data: new Uint8ClampedArray(width * height * 4) }),
    putImageData() {},
  } as never)
  vi.spyOn(HTMLCanvasElement.prototype, 'toDataURL').mockReturnValue('data:image/png;base64,')
  vi.spyOn(console, 'warn').mockImplementation(() => {})
  maps.length = 0
  requests = []
  features = []
})

afterEach(async () => {
  await act(async () => root.unmount())
  vi.useRealTimers()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

test('one map for the whole visit: languages, back, side panel and new data', async () => {
  await open('/en/')
  expect(maps).toHaveLength(1)
  await act(async () => {
    maps[0].emit('style.load')
    maps[0].emit('load')
  })
  const dataRequests = requests.filter((url) => url.includes('/api/focos')).length

  expect([text('h1'), document.title]).toEqual(['FIRE IN FOCUS', 'Fire in Focus · Satellite heat detections on a 3D globe'])
  await click('.languages a[lang="pt-BR"]')
  expect(window.location.pathname).toBe('/pt/')
  expect([text('h1'), document.title]).toEqual(['FOGO EM FOCO', 'Fogo em Foco · Focos de calor no mundo em um globo 3D'])
  await click('.languages a[lang="en"]')
  await act(async () => {
    window.history.replaceState(null, '', '/pt/')
    window.dispatchEvent(new PopStateEvent('popstate'))
  })
  expect(maps[0].padding.left).toBeGreaterThan(0)
  await click('.menu [data-panel="day"]')
  expect(openPanel()).toBeNull()
  await globeSlides()
  expect(maps[0].padding.left).toBe(MENU_ONLY)
  await show('wind')
  await globeSlides()
  expect(maps[0].padding.left).toBeGreaterThan(MENU_ONLY)
  expect(requests.filter((url) => url.includes('/api/focos'))).toHaveLength(dataRequests)

  maps[0].setData.mockClear()
  await act(async () => vi.advanceTimersByTimeAsync(REFRESH_MS + 1000))
  await settle()
  expect(maps[0].setData).toHaveBeenCalled()

  expect(maps).toHaveLength(1)
  expect(maps[0].removed).toBe(false)
  expect(requests.some((url) => url.includes('historico'))).toBe(false)
})

test('without WebGL, as in search engine crawlers, the page presents the site instead of an error', async () => {
  vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null)
  await open('/en/')
  expect(maps).toHaveLength(0)
  expect(text('.globe-message')).toBe('')
  expect(text('.about')).toContain('See satellite heat detections from around the world on a 3D globe')
  expect(text('.about')).toContain('It does not confirm a fire.')
  await click('.languages a[lang="pt-BR"]')
  expect(text('.about')).toContain('Para ver o globo, use um navegador com WebGL')
})

test('a refused map is removed and never created again', async () => {
  await open('/en/')
  await act(async () => maps[0].emit('error', { error: { status: 401 } }))
  await click('.languages a[lang="pt-BR"]')
  await act(async () => vi.advanceTimersByTimeAsync(REFRESH_MS + 1000))
  await settle()
  expect(maps).toHaveLength(1)
  expect(maps[0].removed).toBe(true)
  expect(document.querySelector('.globe-message')?.textContent).toContain('O globo não está disponível')
})

test('the labels Mapbox gives to screen readers follow the language', async () => {
  await open('/en/')
  expect(label('.globe canvas')).toBe('Map')
  expect(label('.mapboxgl-ctrl-attrib-button')).toBe('Toggle attribution')
  expect(label('.mapboxgl-ctrl-logo')).toBe('Mapbox homepage')
  await click('.languages a[lang="pt-BR"]')
  expect(label('.globe canvas')).toBe('Mapa')
  expect(label('.mapboxgl-ctrl-attrib-button')).toBe('Mostrar ou ocultar créditos')
  expect(label('.mapboxgl-ctrl-logo')).toBe('Página inicial do Mapbox')
  expect(document.querySelector<HTMLElement>('.mapboxgl-ctrl-icon')?.title).toBe('Mostrar ou ocultar créditos')
})

test('a page opened in Portuguese creates the map with Portuguese labels', async () => {
  await open('/pt/')
  expect(maps).toHaveLength(1)
  expect(label('.globe canvas')).toBe('Mapa')
  expect(label('.mapboxgl-ctrl-attrib-button')).toBe('Mostrar ou ocultar créditos')
  expect(label('.mapboxgl-ctrl-logo')).toBe('Página inicial do Mapbox')
})

test('the Earth images cover the map colors but not roads, borders, names or detections', async () => {
  await open('/en/')
  await act(async () => maps[0].emit('style.load'))
  expect(maps[0].layers.map(({ id }) => id)).toEqual([
    'water',
    'earth',
    'earth-close',
    'earth-water',
    'road-simple',
    'admin-0-boundary',
    'country-label',
    'credits',
    'hotspots-glow',
    'hotspots-core',
  ])
  const paint = (id: string) => maps[0].layers.find((layer) => layer.id === id)!.paint
  // De longe, nada é pedido à NASA: só a imagem servida pelo site.
  expect(maps[0].layers.find(({ id }) => id === 'earth-close')?.minzoom).toBeGreaterThan(3)
  expect(paint('country-label')['text-color']).toBe('#f4f6fa')
  expect(paint('admin-0-boundary')['line-color']).toBe('rgba(255, 255, 255, 0.55)')
})

const spot = {
  type: 'Feature',
  geometry: { type: 'Point', coordinates: [-56.1, -15.6] },
  properties: { frp: 12, frpBand: 1, satellite: 'N20', dayNight: 'D', confidence: 'n', acquiredAt: '2026-12-22T17:00:00Z' },
}

test('choosing a detection opens its details and flies there, never farther away', async () => {
  features = [spot]
  await open('/en/')
  const clickSpot = () =>
    act(async () => maps[0].emit('click', { features: [{ id: 0, properties: spot.properties }] }))
  await clickSpot()
  expect(document.querySelector('.detail')).not.toBeNull()
  expect(maps[0].flyTo).toHaveBeenCalledTimes(1)
  expect(maps[0].flyTo.mock.calls[0][0]).toMatchObject({ center: [-56.1, -15.6], zoom: 9 })

  await click('.detail .icon-button')
  expect(document.querySelector('.detail')).toBeNull()
  expect(maps[0].flyTo).toHaveBeenCalledTimes(1)

  maps[0].zoom = 12
  await clickSpot()
  expect(maps[0].flyTo.mock.calls[1][0].zoom).toBe(12)
})

test('each fact stays for ten seconds while the bar loses one part per second', async () => {
  features = Array.from({ length: 300 }, () => spot)
  await open('/pt/')
  await show('facts')
  const state = () => [
    document.querySelector('.facts-position')?.textContent,
    document.querySelectorAll('.facts-timer .spent').length,
  ]
  expect(state()).toEqual(['1 de 12', 0])
  await act(async () => vi.advanceTimersByTimeAsync(9000))
  expect(state()).toEqual(['1 de 12', 9])
  await act(async () => vi.advanceTimersByTimeAsync(1000))
  expect(state()).toEqual(['2 de 12', 0])
  expect(document.querySelectorAll('.fact:not(.fact-hidden)')).toHaveLength(1)
  expect(document.querySelector('.facts')?.textContent).toContain('pelos 265 minutos do dia até agora')
  await click('.languages a[lang="en"]')
  expect(document.querySelector('.facts')?.textContent).toContain('by the 265 minutes of the day so far')
})

test('the globe ends up centered when a zoom or a flight interrupts the panel motion', async () => {
  await open('/en/')
  const stop = async () => {
    await act(async () => maps[0].emit('moveend'))
    await settle()
  }
  maps[0].interrupt = true
  await click('.menu [data-panel="day"]')
  // O painel sai primeiro; o globo ainda não se mexeu.
  expect(maps[0].easeTo).not.toHaveBeenCalled()
  await globeSlides()
  expect(maps[0].padding.left).toBe(168)
  maps[0].interrupt = false
  // Ainda em movimento: nada recomeça.
  maps[0].zooming = true
  await stop()
  expect(maps[0].padding.left).toBe(168)
  maps[0].zooming = false
  await stop()
  expect(maps[0].padding.left).toBe(MENU_ONLY)

  // Aberta no meio de um voo: só desloca quando ele termina, uma vez.
  maps[0].zooming = true
  await show('day')
  await globeSlides()
  expect(maps[0].padding.left).toBe(MENU_ONLY)
  maps[0].zooming = false
  await stop()
  expect(maps[0].padding.left).toBeGreaterThan(MENU_ONLY)
  const slides = maps[0].easeTo.mock.calls.length
  await stop()
  expect(maps[0].easeTo).toHaveBeenCalledTimes(slides)
})

test('with reduced motion the globe and the panel still move, only faster', async () => {
  features = [spot]
  const durations = async (reduced: boolean) => {
    vi.stubGlobal('matchMedia', (query: string) => ({
      matches: reduced && query.includes('reduced-motion'),
      addEventListener() {},
      removeEventListener() {},
    }))
    maps.length = 0
    await open('/en/')
    Object.defineProperty(document.querySelector('.globe'), 'clientWidth', { value: 1440 })
    await act(async () => maps[0].emit('click', { features: [{ id: 0, properties: spot.properties }] }))
    await click('.menu [data-panel="day"]')
    await globeSlides()
    const [flight, slide] = [maps[0].flyTo.mock.calls[0][0], maps[0].easeTo.mock.calls[0][0]]
    // O cartão fica à direita: o ponto para à esquerda do centro.
    expect(flight.offset[0]).toBeLessThan(0)
    // Sem essential, o Mapbox trocaria a animação por um salto.
    expect([flight.essential, slide.essential]).toEqual([true, true])
    return [flight.duration, slide.duration]
  }
  const full = await durations(false)
  await act(async () => root.unmount())
  const reduced = await durations(true)
  expect(reduced[0]).toBeGreaterThan(0)
  expect(reduced[1]).toBeGreaterThan(0)
  expect(reduced[0]).toBeLessThan(full[0])
  expect(reduced[1]).toBeLessThan(full[1])
})

test('the details have a button that closes them and flies back to the whole globe', async () => {
  features = [spot]
  await open('/pt/')
  await act(async () => maps[0].emit('click', { features: [{ id: 0, properties: spot.properties }] }))
  const back = () => document.querySelector<HTMLElement>('.detail .back-button')
  expect(back()?.textContent).toBe('Voltar à visão padrão')
  await click('.languages a[lang="en"]')
  expect(back()?.textContent).toBe('Back to default view')
  await click('.detail .back-button')
  expect(document.querySelector('.detail')).toBeNull()
  expect(maps[0].flyTo).toHaveBeenCalledTimes(2)
  const { center, zoom } = maps[0].flyTo.mock.calls[1][0]
  expect(center).toEqual([-20, 5])
  expect(zoom).toBeLessThan(2)
  expect(maps).toHaveLength(1)
})

const text = (selector: string) => document.querySelector(selector)?.textContent?.replace(/\u00a0/g, ' ')
const days = () => requests.filter((url) => url.includes('/api/focos')).map((url) => url.split('date=')[1])
const slider = () => document.querySelector<HTMLInputElement>('.timeline input')!

/** Arrasta até ``position`` (29 é hoje) no painel do dia e volta ao que estava aberto; ``release`` solta. */
async function drag(position: number, release = true) {
  const before = document.querySelector<HTMLElement>('.menu [aria-expanded="true"]')?.dataset.panel ?? 'day'
  await show('day')
  await act(async () => {
    slider().dispatchEvent(new Event('pointerdown', { bubbles: true }))
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(slider(), String(position))
    slider().dispatchEvent(new Event('input', { bubbles: true }))
    if (release) slider().dispatchEvent(new Event('change', { bubbles: true }))
  })
  await settle()
  if (release) await show(before)
}

async function goBack() {
  await act(async () => window.history.back())
  await act(async () => vi.waitFor(() => vi.advanceTimersByTimeAsync(20)))
  await settle()
}

test('today is the UTC day and refreshes; the page follows midnight', async () => {
  features = [spot]
  await open('/pt/', false)
  expect(days()).toEqual(['2026-12-23'])
  expect(text('.panel .status-total')).toBe('1 detecções hoje, 23/12/2026 (UTC)')
  expect(text('.timeline-day')).toBe('Hoje')
  await act(async () => vi.advanceTimersByTimeAsync(REFRESH_MS))
  expect(days()).toEqual(['2026-12-23', '2026-12-23'])

  vi.setSystemTime(new Date('2026-12-24T00:00:01Z'))
  await act(async () => vi.advanceTimersByTimeAsync(16_000))
  await settle()
  expect(days().at(-1)).toBe('2026-12-24')
  expect(window.location.pathname).toBe('/pt/')
})

test('dragging shows the date at once and loads the day only on release', async () => {
  features = Array.from({ length: 300 }, () => spot)
  await open('/pt/', false)
  await act(async () => maps[0].emit('style.load'))
  await act(async () => maps[0].emit('click', { features: [{ id: 0, properties: spot.properties }] }))
  expect(document.querySelector('.detail')).not.toBeNull()

  await drag(26, false)
  expect(text('.timeline-day')).toBe('20/12/2026')
  expect(days()).toEqual(['2026-12-23'])

  maps[0].setData.mockClear()
  await drag(26)
  expect(window.location.pathname).toBe('/pt/20122026')
  expect(days()).toEqual(['2026-12-23', '2026-12-20'])
  expect(text('.panel .status-total')).toBe('300 detecções em 20/12/2026 (UTC)')
  expect(text('.timeline-ends')).toBe('24/11Hoje')
  expect(document.querySelector('.detail')).toBeNull()
  // Os pontos do dia anterior saem antes de os novos chegarem.
  expect(maps[0].setData.mock.calls.map(([data]) => data.features.length)).toEqual([0, 300])

  // Idioma mantém o dia e não pede nada de novo.
  await click('.languages a[lang="en"]')
  expect(window.location.pathname).toBe('/en/20122026')
  expect(text('.panel .status-total')).toBe('300 detections on 20 Dec 2026 (UTC)')
  await show('facts')
  expect(text('.facts')).toContain('by the 1,440 minutes of the day. In')
  await show('day')
  expect(days()).toHaveLength(2)

  // Um dia passado não se atualiza sozinho.
  await act(async () => vi.advanceTimersByTimeAsync(3 * REFRESH_MS))
  expect(days()).toHaveLength(2)

  await goBack()
  expect(window.location.pathname).toBe('/pt/20122026')
  await goBack()
  expect(window.location.pathname).toBe('/pt/')
  expect(text('.timeline-day')).toBe('Hoje')
  expect(slider().value).toBe('29')
  expect(maps).toHaveLength(1)
})

test('arrow keys load only the day where the person stops', async () => {
  await open('/en/', false)
  for (const position of [28, 27, 26]) {
    await act(async () => {
      slider().dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowLeft', bubbles: true }))
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(slider(), String(position))
      slider().dispatchEvent(new Event('input', { bubbles: true }))
      slider().dispatchEvent(new Event('change', { bubbles: true }))
      await vi.advanceTimersByTimeAsync(100)
    })
  }
  expect(slider().getAttribute('aria-valuetext')).toBe('20 Dec 2026')
  expect(window.location.pathname).toBe('/en/')
  await act(async () => vi.advanceTimersByTimeAsync(500))
  await settle()
  expect(window.location.pathname).toBe('/en/20122026')
  expect(days()).toEqual(['2026-12-23', '2026-12-20'])
})

test('no detections, failure and wrong dates say different things', async () => {
  await open('/pt/20122026', false)
  expect(text('.panel .status')).toBe('Sem dados para 20/12/2026.')
  await show('facts')
  expect(text('.panel-message')).toBe('Sem curiosidades para este dia.')
  await act(async () => root.unmount())

  failing = true
  requests = []
  await open('/pt/20122026', false)
  expect(text('.data-notice .notice')).toContain('Dados indisponíveis no momento.')
  expect(text('.panel')).not.toContain('Sem dados')
  await show('facts')
  expect(text('.panel-message')).toBe('As curiosidades aparecem quando os dados do dia carregarem.')
  await show('day')
  failing = false
  features = [spot]
  await click('.data-notice .notice button')
  expect(days()).toEqual(['2026-12-20', '2026-12-20'])
  expect(text('.panel .status-total')).toBe('1 detecções em 20/12/2026 (UTC)')
  await act(async () => root.unmount())

  requests = []
  for (const [path, title] of [
    ['/pt/31022026', 'Data inválida.'],
    ['/pt/2012', 'Data inválida.'],
    ['/pt/23112026', 'Data indisponível.'],
    ['/pt/24122026', 'Data indisponível.'],
  ]) {
    await open(path, false)
    expect(text('.data-notice .notice strong'), path).toBe(title)
    await show('facts')
    expect(text('.panel-message'), path).toBe(title)
    await show('day')
    if (path !== '/pt/24122026') await act(async () => root.unmount())
  }
  expect(days()).toEqual([])
  await click('.data-notice .notice a')
  expect(window.location.pathname).toBe('/pt/')
  expect(days()).toEqual(['2026-12-23'])
})

test('each half of the fact card turns it and restarts the ten seconds', async () => {
  features = [spot]
  await open('/pt/', false)
  await show('facts')
  const [previous, next] = document.querySelectorAll<HTMLButtonElement>('.fact-half')
  expect([previous, next].map((half) => half.getAttribute('aria-label'))).toEqual([
    'Curiosidade anterior',
    'Próxima curiosidade',
  ])
  const press = (half: HTMLButtonElement) => act(async () => half.click())
  await press(previous)
  expect(text('.facts-position')).toBe('9 de 9')
  await press(next)
  expect(text('.facts-position')).toBe('1 de 9')
  await act(async () => vi.advanceTimersByTimeAsync(8500))
  await press(next)
  expect(text('.facts-position')).toBe('2 de 9')
  expect(document.querySelectorAll('.facts-timer .spent')).toHaveLength(0)
  expect(text('.facts [aria-live]')).toContain('das detecções estão na faixa mais fraca')
  await act(async () => vi.advanceTimersByTimeAsync(9900))
  expect(text('.facts-position')).toBe('2 de 9')
  await act(async () => vi.advanceTimersByTimeAsync(200))
  expect(text('.facts-position')).toBe('3 de 9')
  expect(text('.facts [aria-live]')).toBe('')
})

/** Uma seta para a esquerda até ``position``, sem esperar a pausa. */
async function arrow(position: number) {
  await act(async () => {
    slider().dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowLeft', bubbles: true }))
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(slider(), String(position))
    slider().dispatchEvent(new Event('input', { bubbles: true }))
    slider().dispatchEvent(new Event('change', { bubbles: true }))
    await vi.advanceTimersByTimeAsync(100)
  })
}

async function endPause() {
  await act(async () => vi.advanceTimersByTimeAsync(500))
  await settle()
}

test('the slider keeps the focus when the new day closes the detail', async () => {
  features = [spot]
  await open('/pt/', false)
  await act(async () => maps[0].emit('style.load'))
  await act(async () => maps[0].emit('click', { features: [{ id: 0, properties: spot.properties }] }))
  await act(async () => slider().focus())
  await arrow(28)
  await endPause()
  expect(document.querySelector('.detail')).toBeNull()
  expect(document.activeElement).toBe(slider())
})

test('pressing the bar without moving it still loads the day chosen with the keys', async () => {
  await open('/pt/', false)
  await arrow(26)
  await act(async () => {
    slider().dispatchEvent(new Event('pointerdown', { bubbles: true }))
    slider().dispatchEvent(new Event('pointerup', { bubbles: true }))
  })
  await endPause()
  expect(window.location.pathname).toBe('/pt/20122026')
  expect(days()).toEqual(['2026-12-23', '2026-12-20'])
})

test('switching language or going to another day during the key pause keeps bar and data together', async () => {
  features = [spot]
  await open('/pt/', false)
  await arrow(26)
  await click('.languages a[lang="en"]')
  await endPause()
  expect(window.location.pathname).toBe('/en/20122026')
  expect(text('.timeline-day')).toBe('20 Dec 2026')

  // Meia-noite no meio da pausa: a tela já mostra o novo hoje e a troca pendente cai.
  await act(async () => root.unmount())
  requests = []
  vi.setSystemTime(new Date('2026-12-23T23:59:45.050Z'))
  await open('/pt/', false)
  // A tela confere o dia a cada 15 s: para um pouco antes, e a meia-noite cai dentro da pausa.
  const elapsed = Date.now() - Date.parse('2026-12-23T23:59:45.050Z')
  await act(async () => vi.advanceTimersByTimeAsync(14_800 - elapsed))
  await arrow(27)
  expect(text('.timeline-day')).toBe('21/12/2026')
  await endPause()
  expect(window.location.pathname).toBe('/pt/')
  expect(text('.timeline-day')).toBe('Hoje')
  expect(days()).toEqual(['2026-12-23', '2026-12-24'])
})

test('the fact card turns only on click, never by passing the mouse', async () => {
  features = [spot]
  await open('/pt/', false)
  await show('facts')
  const next = document.querySelector<HTMLButtonElement>('.fact-half-next')!
  await act(async () => {
    for (const type of ['pointerover', 'mouseover']) next.dispatchEvent(new MouseEvent(type, { bubbles: true }))
    await vi.advanceTimersByTimeAsync(3000)
  })
  expect(text('.facts-position')).toBe('1 de 9')
  await act(async () => next.click())
  expect(text('.facts-position')).toBe('2 de 9')
})

test('the clocks show the time in UTC and GMT-3', async () => {
  vi.setSystemTime(new Date('2026-12-23T19:30:00Z'))
  await open('/pt/', false)
  const clocks = [...document.querySelectorAll('.clock')]
  expect(clocks.map((clock) => clock.querySelector('.visually-hidden')?.textContent)).toEqual(['19:30', '16:30'])
  expect(clocks.map((clock) => clock.querySelector('strong')?.textContent)).toEqual(['19:30', '16:30'])
})

const trackDays = () => requests.filter((url) => url.includes('/api/trajetorias')).map((url) => url.split('date=')[1])
const kinds = (data: TrackData) => new Set(data.features.map(({ geometry }) => geometry.type))

async function openWithGlobe(path: string) {
  await open(path, false)
  await act(async () => {
    maps[0].emit('style.load')
    maps[0].emit('load')
  })
}

test('tracks start off, then the satellites move with the clock and one request', async () => {
  features = [spot]
  await openWithGlobe('/pt/')
  await show('satellites')
  const button = document.querySelector('.tracks .switch')!
  expect(button.getAttribute('aria-checked')).toBe('false')
  expect(trackDays()).toEqual([])
  expect(maps[0].tracks).toBeNull()

  await toggle('satellites')
  expect(button.getAttribute('aria-checked')).toBe('true')
  expect(text('.tracks-names')).toBe('NOAA-20NOAA-21')
  expect(text('.tracks-note')).toBe('Última volta de cada satélite. Posição calculada, aproximada.')
  expect(maps[0].tracks!.attribution).toContain('CelesTrak')
  expect(kinds(maps[0].tracks!.data)).toEqual(new Set(['LineString']))
  expect(maps[0].markers.map(({ element }) => element.innerHTML.match(/fill="(#\w+)"/)?.[1])).toEqual(['#8fe3ff', '#c9b2ff'])
  // Linha atrás das detecções.
  const ids = maps[0].layers.map(({ id }) => id)
  expect(ids.indexOf('tracks-line')).toBeLessThan(ids.indexOf('hotspots-glow'))

  const { setData } = maps[0].tracks!
  const satellite = () => maps[0].markers[0].position
  await act(async () => vi.advanceTimersByTimeAsync(1000))
  const before = satellite()
  await act(async () => vi.advanceTimersByTimeAsync(60 * 60_000))
  expect(satellite()).not.toEqual(before)
  expect(maps[0].markers).toHaveLength(2)
  expect(maps[0].markers.every(({ element }) => element.getAttribute('aria-hidden') === 'true')).toBe(true)
  // A linha termina no satélite.
  const line = (setData.mock.lastCall![0] as TrackData).features[3].geometry.coordinates.at(-1) as unknown as number[]
  expect(Math.cos(((line[0] - satellite()[0]) * Math.PI) / 180)).toBeCloseTo(1, 6)
  expect(trackDays()).toEqual(['2026-12-23'])

  await click('.languages a[lang="en"]')
  expect(text('.tracks-note')).toContain('Last orbit of each satellite.')
  await toggle('satellites')
  expect(maps[0].tracks).toBeNull()
  expect(maps[0].markers).toHaveLength(0)
  // Nomes e nota não dependem do interruptor.
  expect(text('.tracks-names')).toBe('NOAA-20NOAA-21')
  expect(text('.tracks-note')).toContain('Last orbit of each satellite.')
  const updates = setData.mock.calls.length
  await act(async () => vi.advanceTimersByTimeAsync(5000))
  expect(setData.mock.calls.length).toBe(updates)
  // Ligar de novo usa a resposta que já veio.
  await toggle('satellites')
  expect(trackDays()).toEqual(['2026-12-23'])
  expect(maps).toHaveLength(1)
})

test('at midnight the satellites keep moving while the new day arrives', async () => {
  vi.setSystemTime(new Date('2026-12-23T23:59:40Z'))
  features = [spot]
  await openWithGlobe('/pt/')
  await toggle('satellites')
  const source = maps[0].tracks
  await act(async () => vi.advanceTimersByTimeAsync(40_000))
  await settle()
  expect(trackDays()).toEqual(['2026-12-23', '2026-12-24'])
  // A mesma camada, nunca retirada: nada pisca.
  expect(maps[0].tracks).toBe(source)
  expect(text('.tracks-note')).toContain('Última volta')
})

test('a past day shows its whole paths, still and without satellites', async () => {
  features = [spot]
  await openWithGlobe('/pt/20122026')
  await toggle('satellites')
  expect(text('.tracks-note')).toContain('Voltas de cada satélite no dia.')
  expect(kinds(maps[0].tracks!.data)).toEqual(new Set(['LineString']))
  await act(async () => vi.advanceTimersByTimeAsync(5000))
  expect(maps[0].tracks!.setData).not.toHaveBeenCalled()
  expect(maps[0].markers).toHaveLength(0)
  // A escolha vale para o próximo dia.
  await drag(27)
  expect(trackDays()).toEqual(['2026-12-20', '2026-12-21'])
  expect(maps[0].tracks).not.toBeNull()
})

test('a track failure has a button to try again and spares the rest', async () => {
  features = [spot]
  tracksFailing = true
  await openWithGlobe('/pt/')
  await toggle('satellites')
  expect(text('.tracks-note')).toBe('Trajetórias indisponíveis no momento. Tentar de novo')
  expect(maps[0].tracks).toBeNull()
  await show('day')
  expect(text('.panel .status-total')).toContain('detecções hoje')
  expect(document.querySelector('.data-notice .notice')).toBeNull()
  await show('satellites')
  tracksFailing = false
  await click('.tracks-note button')
  expect(text('.tracks-note')).toContain('Última volta')
  expect(maps[0].tracks).not.toBeNull()
})

test('a failure at midnight keeps the satellites and tries again by itself', async () => {
  vi.setSystemTime(new Date('2026-12-23T23:59:40Z'))
  features = [spot]
  await openWithGlobe('/pt/')
  await toggle('satellites')
  const source = maps[0].tracks
  tracksFailing = true
  await act(async () => vi.advanceTimersByTimeAsync(3 * 60_000))
  await settle()
  expect(maps[0].tracks).toBe(source)
  expect(text('.tracks-note')).toContain('Última volta')
  tracksFailing = false
  await act(async () => vi.advanceTimersByTimeAsync(61_000))
  await settle()
  const asked = trackDays().length
  expect(asked).toBeGreaterThan(3)
  expect(maps[0].tracks).toBe(source)
  await act(async () => vi.advanceTimersByTimeAsync(60 * 60_000))
  expect(trackDays()).toHaveLength(asked)
  expect(text('.tracks-note')).toContain('Última volta')
})

test('if failures outlast the old answer, the message appears and requests stop', async () => {
  vi.setSystemTime(new Date('2026-12-23T23:59:40Z'))
  features = [spot]
  await openWithGlobe('/pt/')
  await toggle('satellites')
  tracksFailing = true
  await act(async () => vi.advanceTimersByTimeAsync(20 * 60_000))
  await settle()
  expect(text('.tracks-note')).toBe('Trajetórias indisponíveis no momento. Tentar de novo')
  expect(maps[0].tracks).toBeNull()
  const asked = trackDays().length
  await act(async () => vi.advanceTimersByTimeAsync(30 * 60_000))
  expect(trackDays()).toHaveLength(asked)
})

test('waking up the next day never shows a satellite stopped in the wrong place', async () => {
  features = [spot]
  await openWithGlobe('/pt/')
  await toggle('satellites')
  tracksFailing = true
  vi.setSystemTime(new Date('2026-12-24T09:00:00Z'))
  await act(async () => vi.advanceTimersByTimeAsync(16_000))
  await settle()
  expect(maps[0].tracks).toBeNull()
  expect(text('.tracks-note')).toContain('Trajetórias indisponíveis no momento.')
})

const windHours = () =>
  requests.filter((url) => url.includes('/api/vento')).map((url) => decodeURIComponent(url.split('time=')[1]))
const windLayer = () => maps[0].layers.find(({ id }) => id === 'wind') as { field: { time: string } } | undefined
const windText = () => text('.wind [role="status"]')?.replace('\u00a0', ' ')

test('wind starts off, sits below names and detections, and follows the hour with the same layer', async () => {
  vi.setSystemTime(new Date('2026-12-23T17:58:30Z'))
  features = [spot]
  await openWithGlobe('/pt/')
  expect(windHours()).toEqual([])
  await show('wind')
  expect(windText()).toBe('')
  expect(text('.wind-legend')).toBe('Velocidade do vento15 km/h50 km/h ou maisSem cor: vento abaixo de 15 km/h.')
  await toggle('wind')
  expect(windHours()).toEqual(['2026-12-23T17'])
  expect(windText()).toBe('Previsão da NOAA para 17:00 UTC.')
  const ids = maps[0].layers.map(({ id }) => id)
  expect(ids.indexOf('wind')).toBeLessThan(ids.indexOf('country-label'))
  expect(ids.indexOf('wind')).toBeLessThan(ids.indexOf('hotspots-glow'))
  expect(ids).toContain('wind-credit')
  // O fundo de cor fica embaixo das fronteiras; as linhas, em cima.
  expect(ids).toContain('wind-speed')
  expect(ids.indexOf('wind-speed')).toBeLessThan(ids.indexOf('admin-0-boundary'))

  const layer = windLayer()
  await act(async () => vi.advanceTimersByTimeAsync(2 * 60_000))
  await settle()
  expect(windHours()).toEqual(['2026-12-23T17', '2026-12-23T18'])
  expect(windText()).toBe('Previsão da NOAA para 18:00 UTC.')
  // A mesma camada, com o vento novo: nada pisca.
  expect(windLayer()).toBe(layer)
  expect(layer!.field.time).toBe('2026-12-23T18:00:00Z')
  expect(maps[0].updateImage).toHaveBeenCalledTimes(1)

  await click('.languages a[lang="en"]')
  expect(windText()).toBe('NOAA forecast for 18:00 UTC.')
  await toggle('wind')
  expect(windLayer()).toBeUndefined()
  expect(maps[0].layers.some(({ id }) => id.startsWith('wind-'))).toBe(false)
  expect(windText()).toBe('')
  expect(maps).toHaveLength(1)
})

test('wind follows the chosen day, always with the hour it is for', async () => {
  features = [spot]
  await openWithGlobe('/en/20122026')
  await toggle('wind')
  expect(windText()).toBe('NOAA estimate for 12:00 UTC.')
  await drag(27)
  expect(windHours()).toEqual(['2026-12-20T12', '2026-12-21T12'])
  expect(windLayer()!.field.time).toBe('2026-12-21T12:00:00Z')
})

test('at midnight the wind goes on into the new day', async () => {
  vi.setSystemTime(new Date('2026-12-23T23:59:40Z'))
  features = [spot]
  await openWithGlobe('/pt/')
  await toggle('wind')
  const layer = windLayer()
  await act(async () => vi.advanceTimersByTimeAsync(60_000))
  await settle()
  expect(windHours().at(-1)).toBe('2026-12-24T00')
  expect(windLayer()).toBe(layer)
  expect(windText()).toBe('Previsão da NOAA para 00:00 UTC.')
})

test('a missing wind has a button to try again and spares the rest', async () => {
  features = [spot]
  windFailing = true
  await openWithGlobe('/pt/20122026')
  await toggle('wind')
  expect(windText()).toBe('Vento indisponível. Tentar de novo')
  expect(windLayer()).toBeUndefined()
  await show('day')
  expect(text('.panel .status-total')).toContain('detecções em')
  expect(document.querySelector('.data-notice .notice')).toBeNull()
  await show('wind')
  windFailing = false
  await click('.wind .link-button')
  expect(windText()).toBe('Estimativa da NOAA para 12:00 UTC.')
  expect(windLayer()).toBeDefined()
})

test('if the new hour fails, the old wind stays with its own hour, but not for long', async () => {
  vi.setSystemTime(new Date('2026-12-23T17:59:40Z'))
  features = [spot]
  await openWithGlobe('/pt/')
  await toggle('wind')
  windFailing = true
  await act(async () => vi.advanceTimersByTimeAsync(30 * 60_000))
  await settle()
  expect(windText()).toBe('Previsão da NOAA para 17:00 UTC.')
  await act(async () => vi.advanceTimersByTimeAsync(2 * 3_600_000))
  await settle()
  expect(windText()).toBe('Vento indisponível. Tentar de novo')
  expect(windLayer()).toBeUndefined()
  windFailing = false
  await act(async () => vi.advanceTimersByTimeAsync(3_600_000))
  await settle()
  // A hora seguinte é pedida sozinha.
  expect(windText()).toBe('Previsão da NOAA para 21:00 UTC.')
})

test('coming back from a day without wind shows the wind that still holds, not an endless loading', async () => {
  vi.setSystemTime(new Date('2026-12-23T17:59:00Z'))
  features = [spot]
  await openWithGlobe('/pt/')
  await toggle('wind')
  windFailing = true
  await drag(26)
  expect(windText()).toBe('Vento indisponível. Tentar de novo')
  await act(async () => vi.advanceTimersByTimeAsync(2 * 60_000))
  await drag(29)
  expect(windText()).toBe('Previsão da NOAA para 17:00 UTC.')
  expect(windLayer()).toBeDefined()
})

test('noon seen as a forecast is asked again once the day has passed', async () => {
  vi.setSystemTime(new Date('2026-12-23T12:30:00Z'))
  features = [spot]
  await openWithGlobe('/pt/')
  await toggle('wind')
  vi.setSystemTime(new Date('2026-12-24T09:00:00Z'))
  await act(async () => vi.advanceTimersByTimeAsync(16_000))
  await settle()
  await drag(28)
  expect(windHours().filter((hour) => hour === '2026-12-23T12')).toHaveLength(2)
  expect(windText()).toBe('Estimativa da NOAA para 12:00 UTC.')
})

test('with reduced motion the wind stays off and each try shows how to turn the option off', async () => {
  let reduced = true
  const listeners = new Set<() => void>()
  vi.stubGlobal('matchMedia', (query: string) => ({
    get matches() {
      return reduced && query.includes('reduced-motion')
    },
    addEventListener: (_: string, listener: () => void) => listeners.add(listener),
    removeEventListener: (_: string, listener: () => void) => listeners.delete(listener),
  }))
  const setReduced = (value: boolean) =>
    act(async () => {
      reduced = value
      listeners.forEach((listener) => listener())
    })
  features = [spot]
  await openWithGlobe('/pt/')
  await show('wind')
  const wind = document.querySelector<HTMLButtonElement>('.wind .switch')!
  expect(document.querySelector('.motion-notice')).toBeNull()

  wind.focus()
  await toggle('wind')
  expect(text('.motion-notice h2')).toBe('Movimento reduzido está ativo')
  expect(document.querySelectorAll('.motion-notice li')).toHaveLength(3)
  expect(wind.getAttribute('aria-checked')).toBe('false')
  expect(windHours()).toEqual([])
  expect(windLayer()).toBeUndefined()

  // Fechado, só volta com outra tentativa; o foco retorna ao interruptor.
  await act(async () => window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' })))
  expect(document.querySelector('.motion-notice')).toBeNull()
  expect(document.activeElement).toBe(wind)
  // Com uma detecção aberta, um Esc fecha só o aviso.
  await act(async () => maps[0].emit('click', { features: [{ id: 0, properties: spot.properties }] }))
  await toggle('wind')
  expect(document.querySelector('.motion-notice')).not.toBeNull()
  await act(async () => window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' })))
  expect(document.querySelector('.motion-notice')).toBeNull()
  expect(document.querySelector('.detail')).not.toBeNull()
  await toggle('wind')

  // Quem já foi para outro controle continua nele quando o aviso sai.
  const day = document.querySelector<HTMLElement>('.menu [data-panel="day"]')!
  day.focus()

  // A opção foi desligada no aparelho: o aviso sai e o vento liga normalmente.
  await setReduced(false)
  expect(document.querySelector('.motion-notice')).toBeNull()
  expect(document.activeElement).toBe(day)
  expect(windLayer()).toBeUndefined()
  await toggle('wind')
  expect(windLayer()).toBeDefined()

  // Ligada com o vento na tela: o vento sai, sem aviso que ninguém pediu.
  await setReduced(true)
  expect(windLayer()).toBeUndefined()
  expect(wind.getAttribute('aria-checked')).toBe('false')
  expect(document.querySelector('.motion-notice')).toBeNull()
})

const forecastText = () => document.querySelector('.forecast [role="status"]')?.textContent
const forecastRequests = () => requests.filter((url) => url.includes('/api/previsao'))

test('the forecast starts off, then draws its hexagons under everything else, and leaves nothing behind', async () => {
  vi.setSystemTime(new Date('2026-12-26T12:00:00Z'))
  forecastRuns = ['2026-12-25']
  await openWithGlobe('/pt/')
  await show('forecast')
  expect(forecastRequests()).toHaveLength(0)
  expect(document.querySelector('.forecast')?.textContent).toContain('Chance de os satélites detectarem calor amanhã, 27/12 (UTC).')
  expect(document.querySelector('.forecast')?.textContent).toContain('Não indica incêndio nem risco de fogo.')

  await click('.panel .switch')
  expect(forecastText()).toBe('Clima: NOAA, previsão de 25/12, 18:00 UTC.')
  const [low, , , high] = maps[0].forecast!.data.features
  expect(low.geometry.coordinates).toHaveLength(2)
  expect(low.geometry.coordinates[0][0]).toEqual([[10, 5], [10.2, 5.1], [10.2, 5.3], [10, 5.4], [9.8, 5.3], [9.8, 5.1], [10, 5]])
  expect(low.geometry.coordinates[1][0][0]).toEqual([11, 5])
  expect(high.properties.color).toBe('#f3eaff')
  const order = () => maps[0].layers.map(({ id }) => id)
  expect(order().indexOf('forecast')).toBeLessThan(order().indexOf('country-label'))
  expect(order().indexOf('forecast')).toBeLessThan(order().indexOf('hotspots-glow'))
  // O vento, ligado depois, fica por cima.
  await toggle('wind')
  expect(order().indexOf('forecast')).toBeLessThan(order().indexOf('wind'))

  await toggle('forecast')
  expect(maps[0].forecast).toBeNull()
  expect(order()).not.toContain('forecast')
  await click('.panel .switch')
  expect(forecastRequests()).toHaveLength(1)
})

test('with the forecast on, the detections hide from afar and cannot be chosen there', async () => {
  vi.setSystemTime(new Date('2026-12-25T12:00:00Z'))
  forecastRuns = ['2026-12-24']
  features = [spot]
  await openWithGlobe('/pt/')
  const paint = () => maps[0].layers.find(({ id }) => id === 'hotspots-core')!.paint['circle-opacity']
  const choose = () => act(async () => maps[0].emit('click', { features: [{ id: 0, properties: spot.properties }] }))
  expect(paint()).toBe(0.88)
  await toggle('forecast')
  expect(paint()).toEqual(['interpolate', ['linear'], ['zoom'], 2.8, 0, 3.8, 0.88])
  await choose()
  maps[0].zoom = 2.9
  await choose()
  expect(document.querySelector('.detail')).toBeNull()
  // De perto, o clique volta.
  maps[0].zoom = 4
  await choose()
  expect(document.querySelector('.detail')).not.toBeNull()
  await click('.panel .switch')
  expect(paint()).toBe(0.88)
})

test('the dots can be turned off, alone: the total stays, the open details close, the forecast stops mentioning them', async () => {
  features = [spot]
  await openWithGlobe('/pt/')
  expect(maps[0].hiddenLayers.size).toBe(0)
  await act(async () => maps[0].emit('click', { features: [{ id: 0, properties: spot.properties }] }))
  expect(document.querySelector('.detail')).not.toBeNull()
  await show('forecast')
  const note = 'Com a previsão ligada, os pontos das detecções somem de longe'
  expect(text('.panel')).toContain(note)
  expect(text('.forecast-basis')).toContain('Estimativa realizada por um modelo treinado com mais de 74 milhões de dados de satélites e de clima: calor, temperatura, umidade, vento, chuva e nuvens, em um intervalo de 2 anos.')

  await show('day')
  await click('.panel .switch')
  expect([...maps[0].hiddenLayers]).toEqual(['hotspots-glow', 'hotspots-core'])
  expect(document.querySelector('.detail')).toBeNull()
  expect(text('.status-total')).toContain('1')
  expect(document.querySelectorAll('.menu-active')).toHaveLength(0)
  await show('forecast')
  expect(text('.panel')).not.toContain(note)

  await show('day')
  await click('.panel .switch')
  expect(maps[0].hiddenLayers.size).toBe(0)
})

test('dots turned off before the globe is ready never appear', async () => {
  await open('/pt/')
  await click('.panel .switch')
  await act(async () => maps[0].emit('style.load'))
  expect([...maps[0].hiddenLayers]).toEqual(['hotspots-glow', 'hotspots-core'])
  await act(async () => maps[0].emit('load'))
  expect(maps[0].hiddenLayers.size).toBe(2)
})

test('a day without a forecast keeps the detections in sight', async () => {
  vi.setSystemTime(new Date('2026-12-26T09:00:00Z'))
  await openWithGlobe('/pt/')
  await toggle('forecast')
  expect(maps[0].layers.find(({ id }) => id === 'hotspots-core')!.paint['circle-opacity']).toBe(0.88)
})

const dayButtons = () => [...document.querySelectorAll<HTMLElement>('.forecast-days button')]
const chosenDay = () => dayButtons().filter((button) => button.getAttribute('aria-pressed') === 'true').map((button) => button.textContent)
const chooseDay = async (index: number) => {
  await act(async () => dayButtons()[index].click())
  await settle()
}

test('the forecast starts with tomorrow and changes to the next two days', async () => {
  vi.setSystemTime(new Date('2026-12-26T12:00:00Z'))
  forecastRuns = ['2026-12-24', '2026-12-25']
  await openWithGlobe('/en/')
  await toggle('forecast')
  expect(dayButtons().map((button) => button.textContent)).toEqual(['Tomorrow, 27 Dec', '28 Dec', '29 Dec'])
  expect(chosenDay()).toEqual(['Tomorrow, 27 Dec'])
  expect(text('.forecast')).toContain('Chance of the satellites detecting heat tomorrow, 27 Dec (UTC).')
  await chooseDay(2)
  expect(chosenDay()).toEqual(['29 Dec'])
  expect(text('.forecast')).toContain('Chance of the satellites detecting heat on 29 Dec (UTC).')
  expect(forecastRequests().map((url) => url.split('?')[1])).toEqual(['date=2026-12-26&ahead=1', 'date=2026-12-26&ahead=3'])
  expect(maps[0].forecast).not.toBeNull()
  // Voltar a um dia já visto não pede de novo.
  await chooseDay(0)
  expect(forecastRequests()).toHaveLength(2)

  // Em um dia passado, os três dias depois dele, sem "amanhã".
  await act(async () => navigate('/en/25122026'))
  await settle()
  expect(dayButtons().map((button) => button.textContent)).toEqual(['26 Dec', '27 Dec', '28 Dec'])
  expect(forecastText()).toBe('Weather: NOAA, forecast from 24 Dec, 18:00 UTC.')
})

test('changing the day never leaves the hexagons of the other one, not even when it fails', async () => {
  vi.setSystemTime(new Date('2026-12-26T12:00:00Z'))
  forecastRuns = ['2026-12-25']
  await openWithGlobe('/pt/')
  await toggle('forecast')
  expect(maps[0].forecast).not.toBeNull()
  forecastFailing = true
  await chooseDay(1)
  expect(maps[0].forecast).toBeNull()
  expect(forecastText()).toBe('Previsão indisponível. Tentar de novo')
})

test('before 08:00 UTC two days use the forecast of the morning before, and the new one appears by itself', async () => {
  vi.setSystemTime(new Date('2026-12-26T06:59:00Z'))
  forecastRuns = ['2026-12-24']
  await openWithGlobe('/pt/')
  await toggle('forecast')
  expect(forecastText()).toBe('Clima: NOAA, previsão de 24/12, 18:00 UTC.')
  await chooseDay(2)
  expect(forecastText()).toBe('A previsão deste dia sai até as 08:00 UTC (05:00 GMT-3).')
  expect(maps[0].forecast).toBeNull()
  await chooseDay(0)
  forecastRuns = ['2026-12-24', '2026-12-25']
  await act(async () => vi.advanceTimersByTimeAsync(2 * 60_000))
  await settle()
  expect(forecastText()).toBe('Clima: NOAA, previsão de 25/12, 18:00 UTC.')
  // A mais nova não muda: nas horas seguintes, ela não é pedida de novo.
  const asked = forecastRequests().length
  await act(async () => vi.advanceTimersByTimeAsync(3 * 60 * 60_000))
  await settle()
  expect(forecastRequests()).toHaveLength(asked)
  expect(maps[0].forecast).not.toBeNull()
})

test('a day without a forecast, late or past, says so, and a failure says something else', async () => {
  vi.setSystemTime(new Date('2026-12-26T09:00:00Z'))
  await openWithGlobe('/en/')
  await toggle('forecast')
  expect(forecastText()).toBe('No forecast for this day.')
  forecastRuns = ['2026-12-24']
  await act(async () => navigate('/en/25122026'))
  await settle()
  expect(forecastText()).toBe('Weather: NOAA, forecast from 24 Dec, 18:00 UTC.')
  forecastFailing = true
  await act(async () => navigate('/en/24122026'))
  await settle()
  expect(forecastText()).toBe('Forecast unavailable. Try again')
  expect(maps[0].forecast).toBeNull()
  forecastFailing = false
  await click('.forecast .link-button')
  expect(forecastText()).toBe('No forecast for this day.')
})

test('at midnight the page moves on to the next day', async () => {
  vi.setSystemTime(new Date('2026-12-26T23:59:30Z'))
  forecastRuns = ['2026-12-25']
  await openWithGlobe('/pt/')
  await toggle('forecast')
  expect(chosenDay()).toEqual(['Amanhã, 27/12'])
  await act(async () => vi.advanceTimersByTimeAsync(60_000))
  await settle()
  expect(chosenDay()).toEqual(['Amanhã, 28/12'])
  expect(forecastRequests().at(-1)).toContain('date=2026-12-27&ahead=1')
  expect(forecastText()).toBe('Clima: NOAA, previsão de 25/12, 18:00 UTC.')
})

test('the countries panel lists the ranking and survives a change of language and day', async () => {
  features = Array.from({ length: 10 }, () => spot)
  countries = {
    count: 7,
    outside: 0,
    ranking: [
      { en: 'Brazil', pt: 'Brasil', total: 4 },
      { en: 'South Sudan', pt: 'Sudão do Sul', total: 1 },
    ],
    strongest: { en: 'Brazil', pt: 'Brasil' },
    north: { latitude: 12.34, country: null },
    south: { latitude: -30.06, country: { en: 'Brazil', pt: 'Brasil' } },
    square: { total: 4, country: { en: 'Brazil', pt: 'Brasil' } },
  }
  await open('/pt/')
  await show('facts')
  // Sem pontos no mar, com potências iguais e menos de 0,1 por minuto, essas três curiosidades não entram.
  expect(text('.facts-position')).toBe('1 de 17')
  const all = [...document.querySelectorAll('.fact')].map((fact) => fact.textContent)
  expect(all).toContain('50% das detecções estão em cinco países ou territóriosA lista está no painel Países.')
  expect(all).toContain('12,3°\u00a0N é a latitude da detecção mais ao norteFica fora dos países do mapa simplificado que usamos: no mar ou numa ilha pequena.')
  expect(all).toContain('30,1°\u00a0S é a latitude da detecção mais ao sulPaís ou território mais próximo: Brasil.')

  await show('countries')
  const rows = () => [...document.querySelectorAll('.ranking li')].map((row) => row.textContent)
  expect(rows()).toEqual(['1Brasil440%', '2Sudão do Sul110%'])
  expect(document.querySelector('.fact-half')).toBeNull()

  await click('.languages a[lang="en"]')
  expect(rows()[1]).toBe('2South Sudan110%')
  await act(async () => navigate('/en/20122026'))
  await settle()
  expect(rows()).toHaveLength(2)

  await show('facts')
  expect(text('.facts-position')).toBe('1 of 17')
})

test('without the count per country the facts stay and the list says it is missing', async () => {
  features = [spot]
  await open('/en/')
  await show('facts')
  expect(text('.facts-position')).toBe('1 of 9')
  await show('countries')
  expect(text('.panel-message')).toBe('Data unavailable right now.')
})

test('a nearly empty day never shows a zero average, a shared first place or a singular count', async () => {
  features = [spot, { ...spot, properties: { ...spot.properties, acquiredAt: '2026-12-23T01:10:00Z' } }]
  await open('/pt/')
  await show('facts')
  const all = [...document.querySelectorAll('.fact')].map((fact) => fact.textContent).join('\n')
  expect(all).not.toContain('por minuto')
  expect(all).not.toContain('é a hora com mais')
  expect(all).not.toMatch(/^1 detecções/m)
})

test('an empty today offers the day before, in both languages, until detections arrive', async () => {
  await open('/en/', false)
  expect(text('.panel .status')).toBe('No detections today so far. The day starts at 00:00 UTC (21:00 GMT-3). View yesterday')
  await show('facts')
  expect(text('.panel-message')).toBe("No facts for today yet. They will appear here when the day's first detections arrive.")
  expect(document.querySelector('.facts button')).toBeNull()
  await act(async () => root.unmount())
  requests = []
  await open('/pt/', false)
  expect(text('.panel .status a')).toBe('Ver ontem')
  await show('facts')
  expect(text('.panel-message')).toBe(
    'Ainda sem curiosidades hoje. Elas aparecem aqui quando chegarem as primeiras detecções do dia.',
  )
  await show('day')
  features = [spot]
  await click('.panel .status a')
  expect(window.location.pathname).toBe('/pt/22122026')
  expect(days()).toEqual(['2026-12-23', '2026-12-22'])
  expect(document.querySelector('.panel .status a')).toBeNull()
  await goBack()
  expect(text('.panel .status-total')).toContain('1 detecções')
  expect(document.querySelector('.panel .status a')).toBeNull()
})

test('the fact card is always there: loading, then waiting for today, then the facts by themselves', async () => {
  const answer = globalThis.fetch
  let release = () => {}
  const held = new Promise<void>((resolve) => (release = resolve))
  vi.stubGlobal('fetch', async (...call: Parameters<typeof fetch>) => {
    if (String(call[0]).includes('/api/focos')) await held
    return answer(...call)
  })
  await open('/pt/', false)
  await show('facts')
  expect(text('.panel-message')).toBe('Carregando curiosidades…')
  release()
  await settle()
  expect(text('.panel-message')).toContain('Ainda sem curiosidades hoje.')
  features = [spot]
  await act(async () => vi.advanceTimersByTimeAsync(10 * 60 * 1000))
  await settle()
  expect(document.querySelector('.panel-message')).toBeNull()
  expect(text('.facts-position')).toContain('1 de ')
})

test('one panel at a time: the icon opens it, closes it and shows which layers are on', async () => {
  features = [spot]
  await openWithGlobe('/pt/')
  const icons = [...document.querySelectorAll<HTMLElement>('.menu [data-panel]')]
  expect(icons.map((icon) => icon.getAttribute('aria-label'))).toEqual([
    'Detecções do dia',
    'Satélites',
    'Vento',
    'Previsão',
    'Curiosidades',
    'Países',
    'Fontes dos dados',
  ])
  expect(text('.panel')).toContain('Uma detecção de calor não é um incêndio confirmado.')
  await toggle('satellites')
  expect(document.querySelectorAll('.panel')).toHaveLength(1)
  expect(document.querySelector('.timeline')).toBeNull()

  // Fechar o painel não desliga a camada, e a bolinha fica.
  await click('.menu [data-panel="satellites"]')
  expect(openPanel()).toBeNull()
  expect(document.querySelector('.card')).toBeNull()
  expect(maps[0].tracks).not.toBeNull()
  expect([...document.querySelectorAll<HTMLElement>('.menu-active')].map((icon) => icon.dataset.panel)).toEqual(['day', 'satellites'])
})

test('failed or old data says so with any panel open, or none', async () => {
  failing = true
  await openWithGlobe('/pt/')
  const notice = document.querySelector('.data-notice')
  for (const id of ['day', 'wind', 'countries']) {
    await show(id)
    expect(text('.data-notice'), id).toContain('Dados indisponíveis no momento.')
  }
  await click('.menu [data-panel="countries"]')
  expect(text('.data-notice')).toContain('Dados indisponíveis no momento.')

  // Uma detecção de 22/12 às 17:00 já está atrasada; o aviso usa o mesmo nó, que o leitor de tela acompanha.
  failing = false
  lastDetectionAt = '2026-12-22T17:00:00Z'
  features = [spot]
  await click('.data-notice button')
  expect(text('.data-notice')).toContain('Dados atrasados:')
  await show('satellites')
  expect(text('.data-notice')).toContain('Dados atrasados:')
  failing = true
  await act(async () => vi.advanceTimersByTimeAsync(REFRESH_MS + 1000))
  await settle()
  expect(text('.data-notice')).toContain('A última atualização falhou.')
  expect(document.querySelector('.data-notice')).toBe(notice)
})

test('Esc closes the panel and gives the focus back to its icon', async () => {
  await open('/pt/')
  await show('satellites')
  document.querySelector<HTMLElement>('.panel .switch')!.focus()
  await act(async () => window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' })))
  expect(openPanel()).toBeNull()
  expect(document.activeElement).toBe(document.querySelector('.menu [data-panel="satellites"]'))
})

test('the theme starts light, changes with one click and is remembered, without a new map', async () => {
  localStorage.clear()
  applySavedTheme()
  await open('/pt/')
  expect(document.documentElement.dataset.theme).toBe('light')
  expect(label('.theme-button')).toBe('Tema escuro')
  await click('.theme-button')
  expect(document.documentElement.dataset.theme).toBe('dark')
  expect(label('.theme-button')).toBe('Tema claro')
  expect(maps).toHaveLength(1)

  // Na próxima visita, a escolha volta.
  document.documentElement.dataset.theme = ''
  applySavedTheme()
  expect(document.documentElement.dataset.theme).toBe('dark')
  localStorage.clear()
})

test('a closing panel leaves the page after its transition, and reopening it in time keeps it', async () => {
  await open('/pt/')
  const press = (id: string) => act(async () => document.querySelector<HTMLElement>(`.menu [data-panel="${id}"]`)!.click())
  await press('day')
  // Ainda na página para sair com transição, mas fora do teclado e do leitor de tela.
  expect(document.querySelector('.panel')?.hasAttribute('inert')).toBe(true)
  await act(async () => vi.advanceTimersByTimeAsync(100))
  await press('wind')
  await act(async () => vi.advanceTimersByTimeAsync(1000))
  expect(openPanel()?.querySelector('h2')?.textContent).toBe('Vento')
  await press('wind')
  await act(async () => vi.advanceTimersByTimeAsync(200))
  expect(document.querySelector('.panel')).toBeNull()
})

test('with storage blocked, the theme button still matches the page when it mounts again', async () => {
  vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
    throw new Error('bloqueado')
  })
  vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
    throw new Error('bloqueado')
  })
  applySavedTheme()
  vi.stubGlobal('matchMedia', (query: string) => ({
    matches: query.includes('max-width'),
    addEventListener() {},
    removeEventListener() {},
  }))
  await open('/pt/')
  await show('sources')
  await click('.theme-button')
  await show('day')
  await show('sources')
  expect(document.documentElement.dataset.theme).toBe('dark')
  expect(label('.theme-button')).toBe('Tema claro')
})

test('the site name stays in place at the top while the panels change', async () => {
  await open('/pt/')
  const brand = document.querySelector('.panel > .brand')
  for (const id of ['wind', 'facts', 'countries', 'sources', 'satellites']) {
    await show(id)
    expect(document.querySelector('.panel > .brand'), id).toBe(brand)
    expect(document.querySelectorAll('.panel h2'), id).toHaveLength(1)
  }
})

test('one Esc closes the detail and leaves the panel open', async () => {
  features = [spot]
  await open('/pt/')
  await act(async () => maps[0].emit('click', { features: [{ id: 0, properties: spot.properties }] }))
  await show('wind')
  const escape = new KeyboardEvent('keydown', { key: 'Escape', cancelable: true })
  await act(async () => window.dispatchEvent(escape))
  expect(escape.defaultPrevented).toBe(true)
  expect(document.querySelector('.detail')).toBeNull()
  expect(openPanel()).not.toBeNull()
  // No navegador o detalhe já saiu da página quando o painel recebe o mesmo Esc: a marca é o que vale.
  const handled = new KeyboardEvent('keydown', { key: 'Escape', cancelable: true })
  handled.preventDefault()
  await act(async () => window.dispatchEvent(handled))
  expect(openPanel()).not.toBeNull()
})

test('closing the panel during the key pause still loads the chosen day', async () => {
  await open('/pt/')
  await arrow(26)
  await click('.menu [data-panel="day"]')
  await act(async () => vi.advanceTimersByTimeAsync(100))
  expect(window.location.pathname).toBe('/pt/20122026')
})

test('on a phone nothing opens by itself, and language and links sit in the data sources', async () => {
  vi.stubGlobal('matchMedia', (query: string) => ({
    matches: query.includes('max-width'),
    addEventListener() {},
    removeEventListener() {},
  }))
  features = [spot]
  await open('/pt/')
  expect(openPanel()).toBeNull()
  expect(text('.card')).toContain('1 detecções hoje')
  expect(document.querySelector('.menu a')).toBeNull()
  await show('sources')
  expect(document.querySelector('.card')).toBeNull()
  await click('.panel .languages a[lang="en"]')
  expect(window.location.pathname).toBe('/en/')
  expect(text('.panel h2')).toBe('Data sources')
  // Escolher uma detecção fecha o painel, que cobriria o detalhe.
  await act(async () => maps[0].emit('click', { features: [{ id: 0, properties: spot.properties }] }))
  expect(openPanel()).toBeNull()
  expect(document.querySelector('.detail')).not.toBeNull()
})
