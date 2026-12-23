import { useEffect, useRef } from 'react'
import type { Hotspot } from '../data/types'
import { useLanguage } from '../i18n/language'

const SATELLITE_NAMES = { N20: 'NOAA-20', N21: 'NOAA-21' }

type DetectionDetailProps = { spot: Hotspot; onClose: () => void; onBack: () => void }

export function DetectionDetail({ spot, onClose, onBack }: DetectionDetailProps) {
  const { t, format } = useLanguage()
  const { frp, satellite, confidence, dayNight, acquiredAt } = spot.properties

  const titleRef = useRef<HTMLHeadingElement>(null)

  // O foco vai para o cartão a cada detecção escolhida e volta para onde estava ao fechar.
  useEffect(() => {
    const previous = document.activeElement
    const card = titleRef.current?.closest('.detail')
    return () => {
      // Se o foco já está em outro lugar (a barra dos dias fecha o cartão), ele fica lá.
      const active = document.activeElement
      if (active && active !== document.body && !card?.contains(active)) return
      if (!(previous instanceof HTMLElement)) return
      // O botão da sidebar pode ter sumido enquanto o cartão estava aberto: vale o que ficou no lugar.
      const visible = (element: Element) => getComputedStyle(element).visibility !== 'hidden'
      const target = visible(previous)
        ? previous
        : [...document.querySelectorAll<HTMLElement>('[aria-controls="sidebar"]')].find(visible)
      target?.focus()
    }
  }, [])
  useEffect(() => titleRef.current?.focus(), [spot])

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  const rows = [
    [t.detailPower, format.power(frp)],
    [t.detailSatellite, SATELLITE_NAMES[satellite]],
    [t.detailConfidence, t.confidence[confidence]],
    [t.detailDayNight, t.dayNight[dayNight]],
    [t.detailWhen, format.dateTime(new Date(acquiredAt))],
    [t.detailCoordinates, format.coordinates(spot.geometry.coordinates)],
  ]
  return (
    <section className="detail" aria-label={t.detailTitle}>
      <header className="detail-header">
        <h2 ref={titleRef} tabIndex={-1}>
          {t.detailTitle}
        </h2>
        <button type="button" className="icon-button" aria-label={t.detailClose} onClick={onClose}>
          ✕
        </button>
      </header>
      <dl className="detail-rows">
        {rows.map(([label, value]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      <p className="small">{t.detailNote}</p>
      <button type="button" className="back-button" onClick={onBack}>
        {t.detailBack}
      </button>
    </section>
  )
}
