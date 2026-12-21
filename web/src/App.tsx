import { useEffect, useMemo, useRef, useState } from 'react'
import 'maplibre-gl/dist/maplibre-gl.css'
import './styles.css'
import { FRP_BANDS } from './data/frp'
import { formatClock, isStale, lastDetectionLabel, loadedAtLabel, STALE_AFTER_HOURS } from './data/freshness'
import { HISTORY_DAYS, lastCompleteDay } from './data/history'
import type { Hotspot } from './data/types'
import { useHistory } from './data/useHistory'
import { useHotspots } from './data/useHotspots'
import { createGlobe, updateHotspots } from './map/globe'
import { FallbackLine, HistoryPanel } from './ui/HistoryPanel'

const WINDOW_HOURS = 24

const dateTime = new Intl.DateTimeFormat('pt-BR', {
  timeZone: 'America/Sao_Paulo',
  day: '2-digit',
  month: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
})

// Relógio de um minuto: o aviso de atraso aparece mesmo sem nova resposta da API.
const NOW_TICK_MS = 60_000

function topState(hotspots: Hotspot[]) {
  const counts = new Map<string, number>()
  for (const spot of hotspots) counts.set(spot.state, (counts.get(spot.state) ?? 0) + 1)
  const [state, count] = [...counts.entries()].sort((a, b) => b[1] - a[1])[0] ?? ['—', 0]
  return { state, count, states: counts.size }
}

function confidenceLabel(code: string): string {
  const map: Record<string, string> = {
    l: 'Baixa',
    n: 'Nominal',
    h: 'Alta',
  }
  return map[code.toLowerCase()] ?? code
}

function latitudeLabel(lat: number): string {
  return `${Math.abs(lat).toFixed(4)}°${lat >= 0 ? 'N' : 'S'}`
}

function App() {
  const containerRef = useRef<HTMLDivElement>(null)
  const mapRef = useRef<ReturnType<typeof createGlobe> | null>(null)
  const dataRef = useRef<Hotspot[]>([])

  const [selectedHotspot, setSelectedHotspot] = useState<Hotspot | null>(null)
  const [curiosityIndex, setCuriosityIndex] = useState(0)
  const [now, setNow] = useState(() => Date.now())
  const data = useHotspots(WINDOW_HOURS)
  const history = useHistory(HISTORY_DAYS)

  const curiosities = useMemo(() => {
    if (data.status !== 'ready' || data.hotspots.length === 0) return []
    const { hotspots, receivedAt } = data
    const byState = new Map<string, number>()
    for (const spot of hotspots) byState.set(spot.state, (byState.get(spot.state) ?? 0) + 1)
    const topState = [...byState.entries()].sort((a, b) => b[1] - a[1])[0]
    const maxFrp = Math.max(...hotspots.map((s) => s.frp))
    const satCount = new Set(hotspots.map((s) => s.satellite)).size
    const lastDay = hotspots.filter((s) => receivedAt - new Date(s.acquiredAt).getTime() < 24 * 3_600_000).length

    return [
      `Maior potência radiativa: ${maxFrp.toFixed(1)} MW`,
      `Estado com mais focos: ${topState?.[0]} (${topState?.[1]} detecções)`,
      `${satCount} satélites diferentes enviando dados`,
      `${lastDay} detecções nas últimas 24 horas`,
      `Cobertura em ${new Set(hotspots.map((s) => s.state)).size} estados brasileiros`,
    ]
  }, [data])

  useEffect(() => {
    if (!containerRef.current) return
    const map = createGlobe(containerRef.current, () => dataRef.current, (spot) => setSelectedHotspot(spot))
    mapRef.current = map
    return () => {
      mapRef.current = null
      map.remove()
    }
  }, [])

  // Só os pontos importam para o mapa: uma falha de atualização não os redesenha.
  const readyHotspots = data.status === 'ready' ? data.hotspots : null

  useEffect(() => {
    if (!readyHotspots) return
    // O mapa lê esta ref ao terminar de carregar, caso os dados cheguem antes dele.
    dataRef.current = readyHotspots
    if (mapRef.current) updateHotspots(mapRef.current, readyHotspots)
  }, [readyHotspots])

  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), NOW_TICK_MS)
    return () => clearInterval(timer)
  }, [])

  useEffect(() => {
    if (curiosities.length === 0) return
    const timer = setInterval(() => setCuriosityIndex((i) => (i + 1) % curiosities.length), 10_000)
    return () => clearInterval(timer)
  }, [curiosities.length])

  const stats = useMemo(() => {
    if (data.status !== 'ready') return null
    const { state, count, states } = topState(data.hotspots)
    const last = data.meta.lastDetectionAt ? new Date(data.meta.lastDetectionAt) : null
    const stale = last !== null && isStale(last, now)

    return {
      total: data.hotspots.length,
      state,
      stateCount: count,
      states,
      lastClock: last ? formatClock(last) : null,
      stale,
      staleLabel: stale && last ? lastDetectionLabel(last, now) : null,
      sourceTotal: data.meta.totalSource,
      refreshFailed: data.refreshFailed,
      loadedLabel: loadedAtLabel(new Date(data.receivedAt), now),
    }
  }, [data, now])

  const loading = data.status === 'loading'
  // Primeira carga falhou: não há dado nenhum para mostrar (#8).
  const unavailable = data.status === 'error'
  // A fonte respondeu, mas sem detecções: não é falha nem atraso.
  const empty = stats !== null && stats.total === 0
  // #10: no estado de falha da primeira carga, o último dia completo guardado entra
  // dentro do aviso cinza. Na atualização que falhou, os dados ao vivo antigos já são
  // mais recentes que qualquer dia guardado: sem fallback.
  const fallbackDay = history.status === 'ready' ? lastCompleteDay(history.data) : null


  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <div className="brand-text">
            <span className="brand-name">FOGO EM FOCO</span>
            <span className="brand-desc">Detecções de focos de calor no Brasil · SIPAM</span>
            <nav className="brand-links" aria-label="Links do projeto">
              <a
                className="brand-link"
                href="https://github.com/Fogo-em-Foco/fogoemfoco"
                target="_blank"
                rel="noopener noreferrer"
                aria-label="GitHub do projeto"
                title="GitHub do projeto"
              >
                <svg viewBox="0 0 16 16" width="18" height="18" fill="currentColor" aria-hidden="true">
                  <path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27s1.36.09 2 .27c1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.01 8.01 0 0 0 16 8c0-4.42-3.58-8-8-8Z" />
                </svg>
              </a>
              <a
                className="brand-link"
                href="https://www.linkedin.com/in/pedroferds/"
                target="_blank"
                rel="noopener noreferrer"
                aria-label="LinkedIn de Pedro"
                title="LinkedIn de Pedro"
              >
                <svg viewBox="0 0 16 16" width="18" height="18" fill="currentColor" aria-hidden="true">
                  <path d="M0 1.146C0 .513.526 0 1.175 0h13.65C15.474 0 16 .513 16 1.146v13.708c0 .633-.526 1.146-1.175 1.146H1.175C.526 16 0 15.487 0 14.854V1.146Zm4.943 12.248V6.169H2.542v7.225h2.401Zm-1.2-8.212c.837 0 1.358-.554 1.358-1.248-.015-.709-.52-1.248-1.342-1.248-.822 0-1.359.54-1.359 1.248 0 .694.521 1.248 1.327 1.248h.016Zm4.908 8.212V9.359c0-.216.016-.432.08-.586.173-.431.568-.878 1.232-.878.869 0 1.216.662 1.216 1.634v3.865h2.401V9.25c0-2.22-1.184-3.252-2.764-3.252-1.274 0-1.845.7-2.165 1.193v.025h-.016l.016-.025V6.169h-2.4c.03.678 0 7.225 0 7.225h2.4Z" />
                </svg>
              </a>
            </nav>
          </div>
        </div>
      </header>

      <section className="top-right-card" aria-label="Última detecção e totais">
        {unavailable ? (
          <div className="top-right-row">
            <span className="top-right-big">Fonte indisponível no momento</span>
          </div>
        ) : empty ? (
          <div className="top-right-row">
            <span className="top-right-big">Nenhuma detecção nas últimas {WINDOW_HOURS} horas</span>
          </div>
        ) : (
          <>
            <div className="top-right-row">
              <span className="top-right-big">
                {loading ? '…' : (stats?.total.toLocaleString('pt-BR') ?? '…')}
              </span>
              detecções de possíveis queimadas no Brasil
            </div>
            {stats?.staleLabel ? (
              <div className="top-right-row">
                <span className="top-right-time">{stats.staleLabel}</span>
              </div>
            ) : loading || stats?.lastClock ? (
              <div className="top-right-row">
                Atualizado pela última vez às{' '}
                <span className="top-right-time">{stats?.lastClock ?? '…'}</span>
              </div>
            ) : null}
          </>
        )}
        {/* Um aviso por vez: falha na frente do atraso. */}
        <div className="top-right-status" role="status" aria-live="polite">
          {unavailable ? (
            <div className="top-right-notice top-right-notice-error">
              <p>A API do SIPAM não respondeu. Tentando de novo a cada 5 minutos.</p>
              {fallbackDay && <FallbackLine day={fallbackDay} />}
            </div>
          ) : stats?.refreshFailed ? (
            <p className="top-right-notice top-right-notice-error">
              <strong>Última atualização falhou.</strong> Mostrando os dados carregados {stats.loadedLabel}.
            </p>
          ) : stats?.stale ? (
            <p className="top-right-notice top-right-notice-stale">
              <strong>Dados atrasados:</strong> sem detecções novas há mais de {STALE_AFTER_HOURS} horas
            </p>
          ) : null}
        </div>
        {history.status === 'ready' && <HistoryPanel history={history.data} />}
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
          <span className="curiosity-label">Curiosidade dos dados<span className="curiosity-note">(Muda a cada 10 segundos)</span></span>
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
                {latitudeLabel(selectedHotspot.lat)}, {Math.abs(selectedHotspot.lon).toFixed(4)}°O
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
