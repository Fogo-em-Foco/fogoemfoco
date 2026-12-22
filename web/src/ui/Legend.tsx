import { FRP_BANDS } from '../data/frp'
import { useLanguage } from '../i18n/language'

export function Legend() {
  const { t } = useLanguage()
  return (
    <details className="block" open>
      <summary className="block-title">{t.legendTitle}</summary>
      <ul className="legend-items">
        {FRP_BANDS.map((band) => (
          <li key={band.label}>
            <span
              className="legend-dot"
              style={{ background: band.color, width: band.radius * 2, height: band.radius * 2 }}
              aria-hidden="true"
            />
            {band.label}
          </li>
        ))}
      </ul>
      <p className="small">{t.legendNote}</p>
    </details>
  )
}
