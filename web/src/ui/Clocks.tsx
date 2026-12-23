import { useEffect, useState } from 'react'
import { useLanguage } from '../i18n/language'
import { CLOCKS } from './clock'

export function Clocks() {
  const { t } = useLanguage()
  const [now, setNow] = useState(() => new Date())

  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), 1000)
    return () => window.clearInterval(timer)
  }, [])

  return (
    <section className="clocks">
      <h2 className="block-title">{t.clocksTitle}</h2>
      <p>
        {CLOCKS.map(({ label, format }) => {
          const [hour, minute] = format.format(now).split(':')
          const night = Number(hour) < 6 || Number(hour) >= 18
          return (
            <span key={label} className={night ? 'clock clock-night' : 'clock'}>
              {label}{' '}
              {/* Uma peça só para o leitor de tela; os dois pontos separados são só visuais. */}
              <span className="visually-hidden">{`${hour}:${minute}`}</span>
              <strong aria-hidden="true">
                {hour}
                <span className="clock-colon">:</span>
                {minute}
              </strong>
            </span>
          )
        })}
      </p>
    </section>
  )
}
