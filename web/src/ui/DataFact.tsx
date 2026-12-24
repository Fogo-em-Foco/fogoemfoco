import { useEffect, useMemo, useState } from 'react'
import { computeFacts } from '../data/facts'
import type { Hotspot, HotspotsMeta } from '../data/types'
import type { DataState } from '../data/useHotspots'
import { useLanguage } from '../i18n/language'
import { buildFacts, type Fact } from './factList'

// Cada curiosidade fica dez segundos: a barra tem uma parte para cada um.
const SECONDS_PER_FACT = 10
const SECONDS = Array.from({ length: SECONDS_PER_FACT }, (_, second) => second)

export type FactsTab = 'facts' | 'countries'
type TabProps = { tab: FactsTab; onTab: (tab: FactsTab) => void }
type DayProps = TabProps & { day: string; isToday: boolean }

/** O cartão fica sempre no lugar: sem curiosidades, diz por quê. */
export function DataFact({ data, ...rest }: DayProps & { data: DataState }) {
  const { t } = useLanguage()
  if (data.status === 'loading') return <FactMessage text={t.factsLoading} />
  if (data.status === 'error') return <FactMessage text={t.factsUnavailable} />
  if (data.hotspots.length > 0) return <DayFacts hotspots={data.hotspots} meta={data.meta} {...rest} />
  if (rest.isToday) return <FactMessage title={t.factsNoneTodayTitle} text={t.factsNoneToday} />
  return <FactMessage text={t.factsNoneDay} />
}

function FactMessage({ title, text }: { title?: string; text: string }) {
  const { t } = useLanguage()
  return (
    <section className="facts" aria-label={t.factTitle}>
      <header className="facts-header">
        <h2 className="block-title">{t.factsTab}</h2>
      </header>
      <p className="facts-message">
        {title && <strong>{title} </strong>}
        {text}
      </p>
    </section>
  )
}

function DayFacts({ hotspots, meta, day, isToday, ...tabs }: DayProps & { hotspots: Hotspot[]; meta: HotspotsMeta }) {
  const page = useLanguage()
  const totals = useMemo(() => computeFacts(hotspots), [hotspots])
  if (!totals) return null
  return <FactCard facts={buildFacts(page, totals, meta, day, isToday)} meta={meta} {...tabs} />
}

function FactCard({ facts, meta, tab, onTab }: TabProps & { facts: Fact[]; meta: HotspotsMeta }) {
  const { language, t, format } = useLanguage()
  // manual: quantas trocas a pessoa fez; cada uma recomeça os dez segundos inteiros.
  // spoken: só a troca pedida é lida em voz alta; a automática não interrompe o leitor de tela.
  const [turn, setTurn] = useState({ position: 0, spent: 0, manual: 0, step: 1, spoken: false })
  const { spent, manual, step, spoken } = turn
  const count = facts.length
  // A quantidade pode mudar com os dados: a posição nunca passa da última.
  const current = Math.min(turn.position, count - 1)
  const ranking = meta.countries?.ranking ?? []
  const showCountries = tab === 'countries' && ranking.length > 0

  // Com a lista de países aberta, as curiosidades esperam.
  useEffect(() => {
    if (showCountries) return
    const timer = window.setInterval(() => {
      setTurn((now) =>
        now.spent + 1 < SECONDS_PER_FACT
          ? { ...now, spent: now.spent + 1 }
          : { ...now, position: (Math.min(now.position, count - 1) + 1) % count, spent: 0, step: 1, spoken: false },
      )
    }, 1000)
    return () => window.clearInterval(timer)
  }, [manual, count, showCountries])

  const turnTo = (step: 1 | -1) =>
    setTurn((now) => ({
      position: (current + step + count) % count,
      spent: 0,
      manual: now.manual + 1,
      step,
      spoken: true,
    }))

  const shown = facts[current]
  const tabs = [
    ['facts', t.factsTab],
    ['countries', t.countriesTab],
  ] as const
  return (
    <section className="facts" aria-label={t.factTitle}>
      <header className="facts-header">
        <h2 className="visually-hidden">{t.factTitle}</h2>
        {ranking.length > 0 ? (
          <div className="facts-tabs">
            {tabs.map(([id, label]) => (
              <button
                key={id}
                type="button"
                aria-pressed={(id === 'countries') === showCountries}
                onClick={() => onTab(id)}
              >
                {label}
              </button>
            ))}
          </div>
        ) : (
          <p className="block-title">{t.factsTab}</p>
        )}
        {!showCountries && <p className="facts-position">{t.factPosition(current + 1, facts.length)}</p>}
      </header>
      {showCountries ? (
        <>
          <ol className="ranking">
            {ranking.map((country, index) => (
              <li key={country.en}>
                <span>{index + 1}</span>
                <strong title={country[language]}>{country[language]}</strong>
                <span>{format.integer(country.total)}</span>
                <span>{format.percent(country.total / meta.total)}</span>
              </li>
            ))}
          </ol>
          <p className="ranking-note">{t.rankingNote}</p>
        </>
      ) : (
        <>
          {/* Todas ocupam o mesmo lugar e só uma aparece: a troca não empurra o resto da sidebar. */}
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
          <button
            type="button"
            className="fact-half fact-half-next"
            aria-label={t.factNext}
            onClick={() => turnTo(1)}
          />
          <p className="visually-hidden" aria-live="polite">
            {spoken && `${shown.value} ${shown.text}. ${shown.note}`}
          </p>
        </>
      )}
    </section>
  )
}
