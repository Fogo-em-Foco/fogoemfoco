import { useEffect, useMemo, useRef, useState } from 'react'
import 'maplibre-gl/dist/maplibre-gl.css'
import './styles.css'
import { FRP_BANDS } from './data/frp'
import { useHotspots } from './data/useHotspots'
import type { Hotspot } from './data/types'
import { createGlobe, updateHotspots } from './map/globe'

const WINDOW_HOURS = 24
const STALE_AFTER_HOURS = 3

const dateTime = new Intl.DateTimeFormat('pt-BR', {
  timeZone: 'America/Sao_Paulo',
  day: '2-digit',
  month: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
})

const clock = new Intl.DateTimeFormat('pt-BR', {
  timeZone: 'America/Sao_Paulo',
  hour: '2-digit',
  minute: '2-digit',
})

function topState(hotspots: Hotspot[]) {
  const counts = new Map<string, number>()
  for (const spot of hotspots) counts.set(spot.state, (counts.get(spot.state) ?? 0) + 1)
  const [state, count] = [...counts.entries()].sort((a, b) => b[1] - a[1])[0] ?? ['—', 0]
  return { state, count, states: counts.size }
}

function confidenceLabel(code: string): string {
  const map: Record<string, string> = {
    n: 'Baixa',
    l: 'Baixa',
    m: 'Média',
    h: 'Alta',
    i: 'Baixa',
  }
  return map[code.toLowerCase()] ?? code
}

function App() {
  const containerRef = useRef<HTMLDivElement>(null)
  const mapRef = useRef<ReturnType<typeof createGlobe> | null>(null)
  const dataRef = useRef<Hotspot[]>([])

  const [selectedHotspot, setSelectedHotspot] = useState<Hotspot | null>(null)
  const [curiosityIndex, setCuriosityIndex] = useState(0)
  const data = useHotspots(WINDOW_HOURS)

  if (data.status === 'ready') dataRef.current = data.hotspots

  const hotspots = data.status === 'ready' ? data.hotspots : []

  const curiosities = useMemo(() => {
    if (hotspots.length === 0) return []
    const byState = new Map<string, number>()
    for (const spot of hotspots) byState.set(spot.state, (byState.get(spot.state) ?? 0) + 1)
    const topState = [...byState.entries()].sort((a, b) => b[1] - a[1])[0]
    const maxFrp = Math.max(...hotspots.map((s) => s.frp))
    const satCount = new Set(hotspots.map((s) => s.satellite)).size
    const now = Date.now()
    const lastDay = hotspots.filter((s) => now - new Date(s.acquiredAt).getTime() < 24 * 3_600_000).length

    return [
      `Maior potência radiativa: ${maxFrp.toFixed(1)} MW`,
      `Estado com mais focos: ${topState?.[0]} (${topState?.[1]} detecções)`,
      `${satCount} satélites diferentes enviando dados`,
      `${lastDay} detecções nas últimas 24 horas`,
      `Cobertura em ${new Set(hotspots.map((s) => s.state)).size} estados brasileiros`,
    ]
  }, [hotspots])

  useEffect(() => {
    if (!containerRef.current) return
    const map = createGlobe(containerRef.current, () => dataRef.current, (spot) => setSelectedHotspot(spot))
    mapRef.current = map
    return () => {
      mapRef.current = null
      map.remove()
    }
  }, [])

  useEffect(() => {
    if (mapRef.current && data.status === 'ready') updateHotspots(mapRef.current, data.hotspots)
  }, [data])

  useEffect(() => {
    if (curiosities.length === 0) return
    const timer = setInterval(() => setCuriosityIndex((i) => (i + 1) % curiosities.length), 10_000)
    return () => clearInterval(timer)
  }, [curiosities.length])

  const stats = useMemo(() => {
    if (data.status !== 'ready') return null
    const { state, count, states } = topState(data.hotspots)
    const last = data.meta.lastDetectionAt ? new Date(data.meta.lastDetectionAt) : null
    const ageHours = last ? (Date.now() - last.getTime()) / 3_600_000 : null

    return {
      total: data.hotspots.length,
      state,
      stateCount: count,
      states,
      lastClock: last ? clock.format(last) : '—',
      lastFull: last ? dateTime.format(last) : '—',
      ageHours,
      stale: ageHours !== null && ageHours >= STALE_AFTER_HOURS,
      sourceTotal: data.meta.totalSource,
    }
  }, [data])

  const loading = data.status === 'loading'


  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <img className="brand-mark" src="/logo.svg" alt="" width={40} height={40} />
          <div className="brand-text">
            <span className="brand-name">FOGO EM FOCO</span>
            <span className="brand-desc">Detecções de focos de calor no Brasil · SIPAM</span>
          </div>
        </div>
      </header>

      <section className="top-right-card" aria-label="Última detecção e totais">
        <div className="top-right-row">
          <span className="top-right-big">
            {loading ? '…' : (stats?.total.toLocaleString('pt-BR') ?? '—')}
          </span>
          detecções de possíveis queimadas no Brasil
        </div>
        <div className="top-right-row">
          Atualizado pela última vez às{' '}
          <span className="top-right-time">
            {loading ? '…' : (stats?.lastClock ?? '—')}
          </span>
        </div>
      </section>

      <div className="globe" ref={containerRef} aria-label="Globo com focos de calor no Brasil" />

      <section className="legend" aria-label="Legenda de potência radiativa">
        <p className="legend-title">Potência radiativa (FRP, MW)</p>
        <ul className="legend-items">
          {FRP_BANDS.map((band) => (
            <li key={band.label}>
              <span
                className="legend-dot"
                style={{ background: band.color, width: band.radius + 2, height: band.radius + 2 }}
                aria-hidden="true"
              />
              <span>{band.label}</span>
            </li>
          ))}
        </ul>
      </section>

      {curiosities.length > 0 && (
        <section className="curiosity curiosity-bottom-left" aria-label="Curiosidade dos dados">
          <span className="curiosity-label">Curiosidade dos dados <span className="curiosity-note">(atualiza a cada 10 s)</span></span>
          <span className="curiosity-text">{curiosities[curiosityIndex]}</span>
        </section>
      )}

      {selectedHotspot && (
        <section className="hotspot-detail hotspot-detail-light" aria-label="Detalhes do foco selecionado">
          <h2 className="hotspot-detail-title">{`Foco #${selectedHotspot.id}`}</h2>
          <button
            type="button"
            className="hotspot-detail-close"
            aria-label="Fechar"
            onClick={() => setSelectedHotspot(null)}
          >
            ✕
          </button>
          <div className="hotspot-detail-body">
            <div className="detail-row">
              <span className="detail-label">Estado</span>
              <span className="detail-value">{selectedHotspot.state}</span>
            </div>
            <div className="detail-row">
              <span className="detail-label">Potência radiativa (FRP)</span>
              <span className="detail-value">{selectedHotspot.frp.toFixed(1)} MW</span>
            </div>
            <div className="detail-row">
              <span className="detail-label">Satélite</span>
              <span className="detail-value">{selectedHotspot.satellite}</span>
            </div>
            <div className="detail-row">
              <span className="detail-label">Confiança</span>
              <span className="detail-value">{confidenceLabel(selectedHotspot.confidence)}</span>
            </div>
            <div className="detail-row">
              <span className="detail-label">Detectado em</span>
              <span className="detail-value">{dateTime.format(new Date(selectedHotspot.acquiredAt))}</span>
            </div>
            <div className="detail-row">
              <span className="detail-label">Coordenada</span>
              <span className="detail-value">
                {selectedHotspot.lat.toFixed(4)}°S, {Math.abs(selectedHotspot.lon).toFixed(4)}°O
              </span>
            </div>
          </div>
          <p className="hotspot-detail-note">
            Detecção de satélite, não incêndio confirmado. Coordenada é estimativa de pixel.
          </p>
        </section>
      )}
    </div>
  )
}

export default App
