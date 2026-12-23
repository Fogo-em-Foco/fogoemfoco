import { FRP_BANDS } from '../data/frp'
import { useLanguage } from '../i18n/language'

export function Legend() {
  const { t } = useLanguage()
  return (
    <section className="legend">
      <h2 className="block-title">{t.legendTitle}</h2>
      <ul className="legend-items">
        {FRP_BANDS.map((band) => (
          <li key={band.label}>
            <span className="legend-slot" aria-hidden="true">
              <span
                className="legend-dot"
                style={{ background: band.color, width: band.radius * 2, height: band.radius * 2 }}
              />
            </span>
            {band.label}
          </li>
        ))}
      </ul>
      <p className="small">{t.legendNote}</p>
    </section>
  )
}
