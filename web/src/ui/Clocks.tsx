import { useEffect, useState } from 'react'
import { useLanguage } from '../i18n/language'

function clock(timeZone: string) {
  return new Intl.DateTimeFormat('en-GB', { timeZone, hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })
}

// Nos nomes "Etc/", o sinal é invertido: Etc/GMT+3 é GMT-3.
const CLOCKS = [
  { label: 'UTC', format: clock('UTC') },
  { label: 'GMT-3', format: clock('Etc/GMT+3') },
]

export function Clocks() {
  const { t } = useLanguage()
  const [now, setNow] = useState(() => new Date())

  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), 1000)
    return () => window.clearInterval(timer)
  }, [])

  return (
    <section className="block">
      <h2 className="block-title">{t.clocksTitle}</h2>
      <p className="clocks">
        {CLOCKS.map(({ label, format }) => (
          <span key={label}>
            {label} <strong>{format.format(now)}</strong>
          </span>
        ))}
      </p>
    </section>
  )
}
