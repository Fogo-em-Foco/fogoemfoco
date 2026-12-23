import { useEffect, useMemo, useRef, useState, type MouseEvent, type PointerEvent } from 'react'
import { startOf } from '../data/day'
import { computeFacts, STRONGEST_FROM_MW, WEAKEST_BELOW_MW } from '../data/facts'
import type { Hotspot, HotspotsMeta } from '../data/types'
import { useLanguage } from '../i18n/language'

// Cada curiosidade fica dez segundos: a barra tem uma parte para cada um.
const SECONDS_PER_FACT = 10
const SECONDS = Array.from({ length: SECONDS_PER_FACT }, (_, second) => second)
const FACT_COUNT = 9
const DAY_MINUTES = 1440
// Parar o mouse numa metade já troca; só atravessar o cartão, não.
const HOVER_MS = 250
// Quem entra e clica quer uma troca, não duas.
const SAME_GESTURE_MS = 500

type Fact = { value: string; text: string; note: string }
type DataFactProps = { hotspots: Hotspot[]; meta: HotspotsMeta; day: string; isToday: boolean }

function Arrow({ path }: { path: string }) {
  return (
    <span className="fact-arrow" aria-hidden="true">
      <svg viewBox="0 0 16 16" width="12" height="12" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <path d={path} />
      </svg>
    </span>
  )
}

export function DataFact({ hotspots, meta, day, isToday }: DataFactProps) {
  const { t, format } = useLanguage()
  // manual: quantas trocas a pessoa fez; cada uma recomeça os dez segundos inteiros.
  // spoken: só a troca pedida é lida em voz alta; a automática não interrompe o leitor de tela.
  const [turn, setTurn] = useState({ current: 0, spent: 0, manual: 0, step: 1, spoken: false })
  const totals = useMemo(() => computeFacts(hotspots), [hotspots])
  const { current, spent, manual, step, spoken } = turn
  const hover = useRef({ timer: 0, turnedAt: 0 })

  useEffect(() => {
    const timer = window.setInterval(() => {
      setTurn((now) =>
        now.spent + 1 < SECONDS_PER_FACT
          ? { ...now, spent: now.spent + 1 }
          : { ...now, current: (now.current + 1) % FACT_COUNT, spent: 0, step: 1, spoken: false },
      )
    }, 1000)
    return () => window.clearInterval(timer)
  }, [manual])

  useEffect(() => {
    const pending = hover.current
    return () => window.clearTimeout(pending.timer)
  }, [])

  const turnTo = (step: 1 | -1, spoken: boolean) =>
    setTurn((now) => ({
      current: (now.current + step + FACT_COUNT) % FACT_COUNT,
      spent: 0,
      manual: now.manual + 1,
      step,
      spoken,
    }))

  const half = (step: 1 | -1) => ({
    type: 'button' as const,
    'aria-label': step === 1 ? t.factNext : t.factPrevious,
    onPointerEnter: (event: PointerEvent) => {
      if (event.pointerType !== 'mouse') return
      window.clearTimeout(hover.current.timer)
      hover.current.timer = window.setTimeout(() => {
        hover.current.turnedAt = Date.now()
        turnTo(step, false)
      }, HOVER_MS)
    },
    onPointerLeave: () => {
      window.clearTimeout(hover.current.timer)
      hover.current.turnedAt = 0
    },
    onClick: (event: MouseEvent) => {
      window.clearTimeout(hover.current.timer)
      // detail é 0 quando o clique vem do teclado: esse sempre vale.
      if (event.detail > 0 && Date.now() - hover.current.turnedAt < SAME_GESTURE_MS) return
      turnTo(step, true)
    },
  })

  if (!totals) return null
  const share = (count: number) => format.percent(count / totals.total)
  // Hoje, só os minutos que já passaram quando o servidor montou a resposta.
  const elapsed = Math.floor((Date.parse(meta.generatedAt) - startOf(day)) / 60_000)
  const minutes = isToday ? Math.min(DAY_MINUTES, Math.max(1, elapsed)) : DAY_MINUTES
  const facts: Fact[] = [
    { value: format.power(totals.maxFrp), ...t.factMaxPower },
    { value: share(totals.weakest), ...t.factWeakest(WEAKEST_BELOW_MW) },
    { value: share(totals.night), ...t.factNight },
    { value: format.power(totals.medianFrp), ...t.factMedian },
    { value: format.integer(totals.strongest), ...t.factStrongest(STRONGEST_FROM_MW) },
    { value: format.integer(Math.round(totals.total / minutes)), ...t.factPerMinute(format.integer(minutes), isToday) },
    { value: format.integer(totals.n20), ...t.factSatellites(format.integer(totals.n21)) },
    { value: share(totals.highConfidence), ...t.factConfidence },
    { value: share(totals.south), ...t.factSouth },
  ]
  const shown = facts[current]
  return (
    <section className="facts">
      <h2 className="block-title">
        {t.factTitle} <span className="block-hint">· {t.factNote}</span>
      </h2>
      {/* Todas ocupam o mesmo lugar e só uma aparece: a troca não empurra o resto da sidebar. */}
      <div className={step === 1 ? 'facts-stack' : 'facts-stack facts-back'}>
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
      {/* Como uma carta: cada metade é um botão por cima do texto. */}
      <button {...half(-1)} className="fact-half">
        <Arrow path="M10 3 5 8l5 5" />
      </button>
      <button {...half(1)} className="fact-half fact-half-next">
        <Arrow path="m6 3 5 5-5 5" />
      </button>
      <p className="visually-hidden" aria-live="polite">
        {spoken && `${shown.value} ${shown.text}. ${shown.note}`}
      </p>
    </section>
  )
}
