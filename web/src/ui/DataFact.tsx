import { useEffect, useMemo, useState } from 'react'
import type { Selection } from '../data/day'
import { computeFacts } from '../data/facts'
import type { Hotspot, HotspotsMeta } from '../data/types'
import type { DataState } from '../data/useHotspots'
import { useLanguage } from '../i18n/language'
import { buildFacts, type Fact } from './factList'

// Cada curiosidade fica dez segundos: a barra tem uma parte para cada um.
const SECONDS_PER_FACT = 10
const SECONDS = Array.from({ length: SECONDS_PER_FACT }, (_, second) => second)

/** Sem curiosidades para mostrar, diz por quê. */
export function DataFact({ selection, data }: { selection: Selection; data: DataState }) {
  const { t } = useLanguage()
  if (selection.kind !== 'day') {
    return <FactMessage text={selection.kind === 'invalid' ? t.invalidTitle : t.outOfRangeTitle} />
  }
  const { day, isToday } = selection
  if (data.status === 'loading') return <FactMessage day={day} text={t.factsLoading} />
  if (data.status === 'error') return <FactMessage day={day} text={t.factsUnavailable} />
  if (data.hotspots.length > 0) {
    return <DayFacts hotspots={data.hotspots} meta={data.meta} day={day} isToday={isToday} />
  }
  if (isToday) return <FactMessage day={day} title={t.factsNoneTodayTitle} text={t.factsNoneToday} />
  return <FactMessage day={day} text={t.factsNoneDay} />
}

function FactMessage({ day, title, text }: { day?: string; title?: string; text: string }) {
  const { t, format } = useLanguage()
  return (
    <section className="facts">
      <header className="facts-header">
        <h2 className="panel-title">{t.panels.facts}</h2>
        {day && <p className="facts-day">{format.day(day)}</p>}
      </header>
      <p className="facts-message">
        {title && <strong>{title} </strong>}
        {text}
      </p>
    </section>
  )
}

type DayFactsProps = { hotspots: Hotspot[]; meta: HotspotsMeta; day: string; isToday: boolean }

function DayFacts({ hotspots, meta, day, isToday }: DayFactsProps) {
  const page = useLanguage()
  const totals = useMemo(() => computeFacts(hotspots), [hotspots])
  if (!totals) return null
  return <FactCard facts={buildFacts(page, totals, meta, day, isToday)} day={page.format.day(day)} />
}

function FactCard({ facts, day }: { facts: Fact[]; day: string }) {
  const { t } = useLanguage()
  // manual: quantas trocas a pessoa fez; cada uma recomeça os dez segundos inteiros.
  // spoken: só a troca pedida é lida em voz alta; a automática não interrompe o leitor de tela.
  const [turn, setTurn] = useState({ position: 0, spent: 0, manual: 0, step: 1, spoken: false })
  const { spent, manual, step, spoken } = turn
  const count = facts.length
  // A quantidade pode mudar com os dados: a posição nunca passa da última.
  const current = Math.min(turn.position, count - 1)

  useEffect(() => {
    const timer = window.setInterval(() => {
      setTurn((now) =>
        now.spent + 1 < SECONDS_PER_FACT
          ? { ...now, spent: now.spent + 1 }
          : { ...now, position: (Math.min(now.position, count - 1) + 1) % count, spent: 0, step: 1, spoken: false },
      )
    }, 1000)
    return () => window.clearInterval(timer)
  }, [manual, count])

  const turnTo = (step: 1 | -1) =>
    setTurn((now) => ({
      position: (current + step + count) % count,
      spent: 0,
      manual: now.manual + 1,
      step,
      spoken: true,
    }))

  const shown = facts[current]
  return (
    <section className="facts">
      <header className="facts-header">
        <h2 className="panel-title">{t.panels.facts}</h2>
        <p className="facts-day">{day}</p>
        <p className="facts-position">{t.factPosition(current + 1, facts.length)}</p>
      </header>
      {/* Todas ocupam o mesmo lugar e só uma aparece: a troca não muda a altura. */}
      <div className={step === 1 ? 'facts-stack' : 'facts-stack facts-back'}>
        {facts.map(({ value, text, note, name }, position) => (
          <div key={text} className={position === current ? 'fact' : 'fact fact-hidden'}>
            <p className={name ? 'fact-lead fact-name' : 'fact-lead'}>
              <strong>{value}</strong> {text}
            </p>
            <p className="fact-note">{note}</p>
          </div>
        ))}
      </div>
      <div className="facts-timer" aria-hidden="true">
        {SECONDS.map((second) => (
          <span key={second} className={second < SECONDS_PER_FACT - spent ? undefined : 'spent'} />
        ))}
      </div>
      {/* Como uma carta: cada metade é um botão por cima do texto. */}
      <button type="button" className="fact-half" aria-label={t.factPrevious} onClick={() => turnTo(-1)} />
      <button type="button" className="fact-half fact-half-next" aria-label={t.factNext} onClick={() => turnTo(1)} />
      <p className="visually-hidden" aria-live="polite">
        {spoken && `${shown.value} ${shown.text}. ${shown.note}`}
      </p>
    </section>
  )
}
