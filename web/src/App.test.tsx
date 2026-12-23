// @vitest-environment jsdom
import { act, StrictMode } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import App from './App'
import { LanguageProvider } from './i18n/LanguageProvider'

// Cada `new Map` conta na cota do Mapbox: estes testes contam quantas vezes isso acontece.
const { maps } = vi.hoisted(() => ({ maps: [] as FakeMap[] }))

type Handler = (event: unknown) => void
type FakeMap = {
  layers: { id: string; type: string; minzoom?: number; paint: Record<string, unknown> }[]
  emit: (type: string, event?: unknown) => void
  removed: boolean
  padding: { left: number }
  zoom: number
  zooming: boolean
  interrupt: boolean
  easeTo: ReturnType<typeof vi.fn>
  setData: ReturnType<typeof vi.fn>
  flyTo: ReturnType<typeof vi.fn>
}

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
    getSource() {
      return { setData: this.setData }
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
    isZooming() {
      return this.zooming
    }
    isMoving() {
      return this.zooming
    }
    easeTo = vi.fn(({ padding }: { padding: { left: number } }) => {
      // Interrompido: parou no meio do caminho.
      this.padding = this.interrupt ? { left: 168 } : padding
    })
    addSource() {}
    addLayer(layer: FakeMap['layers'][number], before?: string) {
      const index = this.layers.findIndex(({ id }) => id === before)
      this.layers.splice(index < 0 ? this.layers.length : index, 0, layer)
    }
    setPaintProperty(id: string, name: string, value: unknown) {
      this.layers.find((layer) => layer.id === id)!.paint[name] = value
    }
    getStyle() {
      return { layers: [...this.layers] }
    }
    setLanguage() {}
    resize() {}
  }
  return { default: { Map: FakeMapbox } }
})

const REFRESH_MS = 10 * 60_000
let root: Root
let requests: string[]
let features: unknown[]

function respond(url: string) {
  requests.push(url)
  const body = url.includes('/api/config')
    ? { mapboxToken: 'pk.test' }
    : { type: 'FeatureCollection', meta: { lastDetectionAt: null, total: 0, invalid: 0 }, features }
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

const label = (selector: string) => document.querySelector(selector)?.getAttribute('aria-label')

async function open(path: string) {
  window.history.replaceState(null, '', path)
  document.body.innerHTML = '<div id="root"></div>'
  root = createRoot(document.getElementById('root')!)
  // StrictMode monta tudo duas vezes em desenvolvimento: é o pior caso para criar mapas a mais.
  await act(async () =>
    root.render(
      <StrictMode>
        <LanguageProvider>
          <App />
        </LanguageProvider>
      </StrictMode>,
    ),
  )
  await settle()
}

beforeEach(() => {
  vi.useFakeTimers()
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  vi.stubGlobal('fetch', vi.fn((url: string) => respond(String(url))))
  vi.stubGlobal('ResizeObserver', class { observe() {} disconnect() {} })
  vi.stubGlobal('matchMedia', () => ({ matches: false, addEventListener() {}, removeEventListener() {} }))
  vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({ getExtension: () => null } as never)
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

  await click('.languages a[lang="pt-BR"]')
  expect(window.location.pathname).toBe('/pt/')
  await click('.languages a[lang="en"]')
  await act(async () => {
    window.history.replaceState(null, '', '/pt/')
    window.dispatchEvent(new PopStateEvent('popstate'))
  })
  expect(maps[0].padding.left).toBeGreaterThan(0)
  await click('.sidebar .icon-button')
  expect(maps[0].padding.left).toBe(0)
  expect(document.activeElement).toBe(document.querySelector('.card .icon-button'))
  await click('.card .icon-button')
  expect(maps[0].padding.left).toBeGreaterThan(0)
  expect(document.activeElement).toBe(document.querySelector('.sidebar .icon-button'))
  expect(requests.filter((url) => url.includes('/api/focos'))).toHaveLength(dataRequests)

  maps[0].setData.mockClear()
  await act(async () => vi.advanceTimersByTimeAsync(REFRESH_MS + 1000))
  await settle()
  expect(maps[0].setData).toHaveBeenCalled()

  expect(maps).toHaveLength(1)
  expect(maps[0].removed).toBe(false)
  expect(requests.some((url) => url.includes('historico'))).toBe(false)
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
  features = [spot]
  await open('/pt/')
  const state = () => [
    document.querySelector('.facts-position')?.textContent,
    document.querySelectorAll('.facts-timer .spent').length,
  ]
  expect(state()).toEqual(['1 de 9', 0])
  await act(async () => vi.advanceTimersByTimeAsync(9000))
  expect(state()).toEqual(['1 de 9', 9])
  await act(async () => vi.advanceTimersByTimeAsync(1000))
  expect(state()).toEqual(['2 de 9', 0])
  expect(document.querySelectorAll('.fact:not(.fact-hidden)')).toHaveLength(1)
  expect(document.querySelector('.facts')?.textContent).toContain('pelos 1.440 minutos das últimas 24 horas')
  await click('.languages a[lang="en"]')
  expect(document.querySelector('.facts')?.textContent).toContain('by the 1,440 minutes of the last 24 hours')
})

test('the globe ends up centered when a zoom or a flight interrupts the panel motion', async () => {
  await open('/en/')
  const stop = async () => {
    await act(async () => maps[0].emit('moveend'))
    await settle()
  }
  maps[0].interrupt = true
  await click('.sidebar .icon-button')
  expect(maps[0].padding.left).toBe(168)
  maps[0].interrupt = false
  // Ainda em movimento: nada recomeça.
  maps[0].zooming = true
  await stop()
  expect(maps[0].padding.left).toBe(168)
  maps[0].zooming = false
  await stop()
  expect(maps[0].padding.left).toBe(0)

  // Aberta no meio de um voo: só desloca quando ele termina, uma vez.
  maps[0].zooming = true
  await click('.card .icon-button')
  expect(maps[0].padding.left).toBe(0)
  maps[0].zooming = false
  await stop()
  expect(maps[0].padding.left).toBeGreaterThan(0)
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
    await click('.sidebar .icon-button')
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
