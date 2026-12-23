import { useEffect, useMemo, useState } from 'react'
import { computeFacts, STRONGEST_FROM_MW, WEAKEST_BELOW_MW } from '../data/facts'
import type { Hotspot } from '../data/types'
import { useLanguage } from '../i18n/language'

// Cada curiosidade fica dez segundos: a barra tem uma parte para cada um.
const SECONDS_PER_FACT = 10
const SECONDS = Array.from({ length: SECONDS_PER_FACT }, (_, second) => second)

type Fact = { value: string; text: string; note: string }

export function DataFact({ hotspots, hours }: { hotspots: Hotspot[]; hours: number }) {
  const { t, format } = useLanguage()
  const [elapsed, setElapsed] = useState(0)
  const totals = useMemo(() => computeFacts(hotspots), [hotspots])

  useEffect(() => {
    const timer = window.setInterval(() => setElapsed((seconds) => seconds + 1), 1000)
    return () => window.clearInterval(timer)
  }, [])

  if (!totals) return null
  const share = (count: number) => format.percent(count / totals.total)
  const minutes = hours * 60
  const facts: Fact[] = [
    { value: format.power(totals.maxFrp), ...t.factMaxPower(hours) },
    { value: share(totals.weakest), ...t.factWeakest(WEAKEST_BELOW_MW) },
    { value: share(totals.night), ...t.factNight },
    { value: format.power(totals.medianFrp), ...t.factMedian },
    { value: format.integer(totals.strongest), ...t.factStrongest(STRONGEST_FROM_MW) },
    { value: format.integer(Math.round(totals.total / minutes)), ...t.factPerMinute(format.integer(minutes), hours) },
    { value: format.integer(totals.n20), ...t.factSatellites(format.integer(totals.n21)) },
    { value: share(totals.highConfidence), ...t.factConfidence },
    { value: share(totals.south), ...t.factSouth },
  ]
  const current = Math.floor(elapsed / SECONDS_PER_FACT) % facts.length
  const spent = elapsed % SECONDS_PER_FACT
  return (
    <section className="facts">
      <h2 className="block-title">
        {t.factTitle} <span className="block-hint">· {t.factNote}</span>
      </h2>
      {/* Todas ocupam o mesmo lugar e só uma aparece: a troca não empurra o resto da sidebar. */}
      <div className="facts-stack">
        {facts.map(({ value, text, note }, position) => (
          <div key={text} className={position === current ? 'fact' : 'fact fact-hidden'}>
            <p className="fact-lead">
              <strong>{value}</strong> {text}
            </p>
            <p className="fact-note">{note}</p>
          </div>
        ))}
      </div>
      <div className="facts-progress">
        <div className="facts-timer" aria-hidden="true">
          {SECONDS.map((second) => (
            <span key={second} className={second < SECONDS_PER_FACT - spent ? undefined : 'spent'} />
          ))}
        </div>
        <p className="facts-position">{t.factPosition(current + 1, facts.length)}</p>
      </div>
    </section>
  )
}
