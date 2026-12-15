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

function App() {
  const containerRef = useRef<HTMLDivElement>(null)
  const mapRef = useRef<ReturnType<typeof createGlobe> | null>(null)
  const dataRef = useRef<Hotspot[]>([])
  const [attempt, setAttempt] = useState(0)
  const data = useHotspots(WINDOW_HOURS, attempt)

  if (data.status === 'ready') dataRef.current = data.hotspots

  useEffect(() => {
    if (!containerRef.current) return
    const map = createGlobe(containerRef.current, () => dataRef.current)
    mapRef.current = map
    return () => {
      mapRef.current = null
      map.remove()
    }
  }, [])

  useEffect(() => {
    if (mapRef.current && data.status === 'ready') updateHotspots(mapRef.current, data.hotspots)
  }, [data])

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
  const failed = data.status === 'error'
  const empty = stats?.total === 0

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="brand-dot" aria-hidden="true" />
          <span className="brand-name">Fogo-em-Foco</span>
        </div>
        <span className={`badge ${failed ? 'badge-warn' : ''}`}>
          {failed ? 'fonte indisponível' : 'ao vivo · SIPAM'}
        </span>
      </header>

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

      <section className="panel" aria-label="Resumo das detecções">
        <div className="panel-row">
          <span className="panel-label">Focos · {WINDOW_HOURS} h</span>
          <span className="panel-value">{loading ? '…' : (stats?.total.toLocaleString('pt-BR') ?? '—')}</span>
        </div>
        <div className="panel-row">
          <span className="panel-label">Estado com mais focos</span>
          <span className="panel-value">
            {loading || !stats ? '…' : stats.state}
            {stats && <em>{stats.stateCount.toLocaleString('pt-BR')}</em>}
          </span>
        </div>
        <div className="panel-row">
          <span className="panel-label">Última detecção</span>
          <span className="panel-value">
            {loading ? '…' : (stats?.lastClock ?? '—')}
            {stats?.ageHours != null && <em>{stats.stale ? `parado há ${Math.round(stats.ageHours)} h` : 'atualizado'}</em>}
          </span>
        </div>

        {failed && (
          <p className="panel-note panel-error">
            Não consegui falar com a fonte agora. {data.message}.
            <button type="button" className="panel-retry" onClick={() => setAttempt((value) => value + 1)}>
              tentar de novo
            </button>
          </p>
        )}

        {!failed && stats && (
          <p className="panel-note">
            {empty
              ? `Nenhuma detecção nas últimas ${WINDOW_HOURS} h. A fonte pode estar sem novas passagens.`
              : `${stats.total.toLocaleString('pt-BR')} de ${stats.sourceTotal.toLocaleString('pt-BR')} detecções da fonte ficaram dentro do Brasil, em ${stats.states} estados.`}
            {' '}Detecções de satélite, não incêndios confirmados. A coordenada é uma estimativa de pixel.
          </p>
        )}

        {loading && <p className="panel-note">Consultando a fonte SIPAM…</p>}
      </section>
    </div>
  )
}

export default App
