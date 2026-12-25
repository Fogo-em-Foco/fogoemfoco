import type { Selection } from '../data/day'
import type { DataState } from '../data/useHotspots'
import { useLanguage } from '../i18n/language'

/** Os países ou territórios com mais detecções do dia; sem a lista, diz por quê. */
export function Countries({ selection, data }: { selection: Selection; data: DataState }) {
  const { language, t, format } = useLanguage()

  function content() {
    if (selection.kind !== 'day') {
      return <p className="facts-message">{selection.kind === 'invalid' ? t.invalidTitle : t.outOfRangeTitle}</p>
    }
    const day = format.day(selection.day)
    if (data.status === 'loading') return <p className="facts-message">{t.loading(day)}</p>
    if (data.status === 'error') return <p className="facts-message">{t.unavailableTitle}</p>
    if (data.hotspots.length === 0) {
      return <p className="facts-message">{selection.isToday ? t.emptyToday : t.emptyDay(day)}</p>
    }
    const { countries, total } = data.meta
    // Há detecções, mas a contagem por país não veio ou todas estão fora dos países do mapa.
    if (!countries?.ranking.length) return <p className="facts-message">{t.unavailableTitle}</p>
    return (
      <>
        <ol className="ranking">
          {countries.ranking.map((country, index) => (
            <li key={country.en}>
              <span>{index + 1}</span>
              <strong title={country[language]}>{country[language]}</strong>
              <span>{format.integer(country.total)}</span>
              <span>{format.percent(country.total / total)}</span>
            </li>
          ))}
        </ol>
        <p className="ranking-note">{t.rankingNote}</p>
      </>
    )
  }

  return (
    <section className="facts">
      <header className="facts-header">
        <h2 className="panel-title">{t.panels.countries}</h2>
        {selection.kind === 'day' && <p className="facts-day">{format.day(selection.day)}</p>}
      </header>
      {content()}
    </section>
  )
}
