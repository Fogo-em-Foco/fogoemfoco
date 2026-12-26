import { shiftDay } from '../data/day'
import { DAYS_AHEAD, FORECAST_BANDS, FORECAST_OUT_BY_HOUR } from '../data/forecast'
import type { ForecastState } from '../data/useForecast'
import { useMinute } from '../data/useToday'
import { useLanguage } from '../i18n/language'
import { PanelHeader } from './PanelHeader'
import { Switch } from './Switch'

export type ForecastProps = {
  /** O dia UTC mostrado na página. */
  day: string
  isToday: boolean
  on: boolean
  onToggle: () => void
  /** Quantos dias depois do dia da página. */
  ahead: number
  onAhead: (ahead: number) => void
  state: ForecastState
  onRetry: () => void
  /** Com os pontos desligados, não há o que explicar sobre eles. */
  spotsOn: boolean
}

/** A previsão experimental. Nunca apresentada como detecção, incêndio ou risco. */
export function Forecast({ day, isToday, on, onToggle, ahead, onAhead, state, onRetry, spotsOn }: ForecastProps) {
  const { t, format } = useLanguage()
  const stillToCome = new Date(useMinute()).getUTCHours() < FORECAST_OUT_BY_HOUR
  // "Amanhã" só faz sentido na página de hoje.
  const label = (days: number) => {
    const date = format.shortDay(shiftDay(day, days))
    return isToday && days === 1 ? t.forecastTomorrow(date) : date
  }
  const chance = isToday && ahead === 1 ? t.forecastChanceTomorrow : t.forecastChance
  return (
    <section className="forecast">
      <PanelHeader title={t.forecastTitle}>
        <Switch on={on} label={t.forecastTitle} onToggle={onToggle} />
      </PanelHeader>
      <div className="forecast-days" role="group" aria-label={t.forecastDays}>
        {DAYS_AHEAD.map((days) => (
          <button key={days} type="button" aria-pressed={days === ahead} onClick={() => onAhead(days)}>
            {label(days)}
          </button>
        ))}
      </div>
      <p className="small">{chance(format.shortDay(shiftDay(day, ahead)))}</p>
      <ul className="legend-items forecast-legend">
        {FORECAST_BANDS.map(({ label, color }) => (
          <li key={label}>
            <span className="forecast-swatch" style={{ background: color }} aria-hidden="true" />
            {label}
          </li>
        ))}
      </ul>
      {spotsOn && <p className="small forecast-spots">{t.forecastSpots}</p>}
      <div className="forecast-basis">
        <p>
          {t.forecastBasis[0]} <strong>{t.forecastBasis[1]}</strong> {t.forecastBasis[2]}
        </p>
        <p className="small">{t.forecastInputs}</p>
        <p className="small" role="status">
          {state.status === 'loading' && t.forecastLoading}
          {state.status === 'error' && (
            <>
              {t.forecastUnavailable}{' '}
              <button type="button" className="link-button" onClick={onRetry}>
                {t.retry}
              </button>
            </>
          )}
          {state.status === 'ready' &&
            (state.view.data.weatherRun
              ? t.forecastWeather(format.dateTime(new Date(state.view.data.weatherRun)))
              : isToday && stillToCome
                ? t.forecastLater
                : t.forecastNone)}
        </p>
      </div>
      <p className="small">{t.forecastNotFire}</p>
    </section>
  )
}
