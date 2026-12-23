import { useEffect, useMemo, useState } from 'react'
import { computeFacts, STRONGEST_FROM_MW, WEAKEST_BELOW_MW } from '../data/facts'
import type { Hotspot } from '../data/types'
import { useLanguage } from '../i18n/language'

const ROTATE_MS = 10_000

type Fact = { value: string; text: string; note: string }

export function DataFact({ hotspots, hours }: { hotspots: Hotspot[]; hours: number }) {
  const { t, format } = useLanguage()
  const [index, setIndex] = useState(0)
  const totals = useMemo(() => computeFacts(hotspots), [hotspots])

  useEffect(() => {
    const timer = window.setInterval(() => setIndex((current) => current + 1), ROTATE_MS)
    return () => window.clearInterval(timer)
  }, [])

  if (!totals) return null
  const share = (count: number) => format.percent(count / totals.total)
  const perMinute = Math.round(totals.total / (hours * 60))
  const facts: Fact[] = [
    { value: format.power(totals.maxFrp), ...t.factMaxPower(hours) },
    { value: share(totals.weakest), ...t.factWeakest(WEAKEST_BELOW_MW) },
    { value: share(totals.night), ...t.factNight },
    { value: format.power(totals.medianFrp), ...t.factMedian },
    { value: format.integer(totals.strongest), ...t.factStrongest(STRONGEST_FROM_MW) },
    { value: format.integer(perMinute), ...t.factPerMinute(hours) },
    { value: format.integer(totals.n20), ...t.factSatellites(format.integer(totals.n21)) },
    { value: share(totals.highConfidence), ...t.factConfidence },
    { value: share(totals.south), ...t.factSouth },
  ]
  return (
    <section className="facts">
      <h2 className="block-title">
        {t.factTitle} <span className="block-hint">· {t.factNote}</span>
      </h2>
      {/* Todas ocupam o mesmo lugar e só uma aparece: a troca não empurra o resto da sidebar. */}
      <div className="facts-stack">
        {facts.map(({ value, text, note }, position) => (
          <div key={text} className={position === index % facts.length ? 'fact' : 'fact fact-hidden'}>
            <p className="fact-lead">
              <strong>{value}</strong> {text}
            </p>
            <p className="small">{note}</p>
          </div>
        ))}
      </div>
    </section>
  )
}
