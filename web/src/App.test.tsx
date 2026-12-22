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
  layers: { id: string; type: string; paint: Record<string, unknown> }[]
  emit: (type: string, event?: unknown) => void; removed: boolean; setData: ReturnType<typeof vi.fn> }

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

function respond(url: string) {
  requests.push(url)
  const body = url.includes('/api/config')
    ? { mapboxToken: 'pk.test' }
    : { type: 'FeatureCollection', meta: { lastDetectionAt: null, total: 0, invalid: 0 }, features: [] }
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
  await click('.sidebar .icon-button')
  await click('.sidebar .icon-button')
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

test('the Earth image covers the map colors but not roads, borders, names or detections', async () => {
  await open('/en/')
  await act(async () => maps[0].emit('style.load'))
  expect(maps[0].layers.map(({ id }) => id)).toEqual([
    'water',
    'earth',
    'road-simple',
    'admin-0-boundary',
    'country-label',
    'hotspots-glow',
    'hotspots-core',
  ])
  const paint = (id: string) => maps[0].layers.find((layer) => layer.id === id)!.paint
  expect(paint('country-label')['text-color']).toBe('#f4f6fa')
  expect(paint('admin-0-boundary')['line-color']).toBe('rgba(255, 255, 255, 0.55)')
})
