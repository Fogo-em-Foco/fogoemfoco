import { useCallback, useRef, useState, type CSSProperties } from 'react'
import './styles.css'
import type { Hotspot } from './data/types'
import { useHotspots } from './data/useHotspots'
import { useLanguage } from './i18n/language'
import { useGlobe } from './map/useGlobe'
import { DetectionDetail } from './ui/DetectionDetail'
import { Sidebar } from './ui/Sidebar'
import { COMPACT_QUERY, useMediaQuery } from './ui/useMediaQuery'

const WINDOW_HOURS = 24
// A descrição em português cabe numa linha e o ✕ fica com 20 px de cada lado.
const SIDEBAR_PX = 400

function App() {
  const { language, t } = useLanguage()
  const compact = useMediaQuery(COMPACT_QUERY)
  // Aberta no computador e fechada no celular, até a pessoa escolher.
  const [choice, setChoice] = useState<boolean | null>(null)
  const open = choice ?? !compact

  const [selected, setSelected] = useState<Hotspot | null>(null)
  // Estável de propósito: se mudasse, o mapa seria recriado (e contaria de novo na cota).
  const select = useCallback((spot: Hotspot) => {
    setSelected(spot)
    // Em tela pequena o painel cobriria o detalhe.
    if (window.matchMedia(COMPACT_QUERY).matches) setChoice(false)
  }, [])
  const closeDetail = useCallback(() => setSelected(null), [])

  const data = useHotspots(WINDOW_HOURS)
  const containerRef = useRef<HTMLDivElement>(null)
  // Só os pontos importam para o mapa: uma falha de atualização não os redesenha.
  const { status: globe, showDefaultView } = useGlobe(containerRef, data.status === 'ready' ? data.hotspots : null, language, open && !compact ? SIDEBAR_PX : 0, select)

  const backToDefaultView = useCallback(() => {
    setSelected(null)
    showDefaultView()
  }, [showDefaultView])

  const totals = compact ? t.totalsInPanel : t.totalsBeside
  const message = {
    loading: t.globeLoading,
    ready: null,
    unavailable: `${t.globeUnavailable} ${totals}`,
    unsupported: `${t.globeUnsupported} ${totals}`,
  }[globe]

  return (
    <div className={open ? 'app app-open' : 'app'} style={{ '--sidebar': `${SIDEBAR_PX}px` } as CSSProperties}>
      <Sidebar data={data} hours={WINDOW_HOURS} open={open} onToggle={() => setChoice(!open)} />
      <main className="stage">
        <div className="globe" ref={containerRef} role="region" aria-label={t.globeLabel} />
        <p className="globe-message" role="status">
          {message}
        </p>
        {selected && <DetectionDetail spot={selected} onClose={closeDetail} onBack={backToDefaultView} />}
      </main>
    </div>
  )
}

export default App
