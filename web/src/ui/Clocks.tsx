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
        {CLOCKS.map(({ label, format }) => (
          <span key={label}>
            {label} <strong>{format.format(now)}</strong>
          </span>
        ))}
      </p>
    </section>
  )
}
