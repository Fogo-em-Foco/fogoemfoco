import { useEffect, useMemo, useState } from 'react'
import type { Hotspot } from '../data/types'
import { useLanguage } from '../i18n/language'

const ROTATE_MS = 10_000

export function DataFact({ hotspots }: { hotspots: Hotspot[] }) {
  const { t, format } = useLanguage()
  const [index, setIndex] = useState(0)

  // Uma passada só, sem Math.max(...lista): com ~100 mil pontos, o spread estoura a pilha.
  const totals = useMemo(() => {
    const result = { maxFrp: 0, n20: 0, n21: 0, night: 0 }
    for (const { properties } of hotspots) {
      result.maxFrp = Math.max(result.maxFrp, properties.frp)
      if (properties.satellite === 'N20') result.n20 += 1
      else result.n21 += 1
      if (properties.dayNight === 'N') result.night += 1
    }
    return result
  }, [hotspots])

  useEffect(() => {
    const timer = window.setInterval(() => setIndex((current) => current + 1), ROTATE_MS)
    return () => window.clearInterval(timer)
  }, [])

  if (hotspots.length === 0) return null
  const facts = [
    t.factMaxPower(format.power(totals.maxFrp)),
    t.factSatellites(format.integer(totals.n20), format.integer(totals.n21)),
    t.factNight(format.percent(totals.night / hotspots.length)),
  ]
  return (
    <section className="block">
      <h2 className="block-title">
        {t.factTitle} <span className="block-hint">· {t.factNote}</span>
      </h2>
      <p className="fact">{facts[index % facts.length]}</p>
    </section>
  )
}
