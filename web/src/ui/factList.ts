import { startOf } from '../data/day'
import { STRONGEST_FROM_MW, WEAKEST_BELOW_MW, type DataFacts } from '../data/facts'
import type { CountryName, HotspotsMeta } from '../data/types'
import type { Format } from '../i18n/format'
import type { Language, Strings } from '../i18n/strings'

const DAY_MINUTES = 1440

/** ``name``: o destaque é um nome, que pede letra menor que um número. */
export type Fact = { value: string; text: string; note: string; name?: boolean }

type Page = { language: Language; t: Strings; format: Format }

/** As curiosidades do dia na tela, na ordem em que passam. */
export function buildFacts(
  { language, t, format }: Page,
  totals: DataFacts,
  meta: HotspotsMeta,
  day: string,
  isToday: boolean,
): Fact[] {
  const countries = meta.countries ?? null
  const share = (count: number) => format.percent(count / totals.total)
  // Hoje, só os minutos que já passaram quando o servidor montou a resposta.
  const elapsed = Math.floor((Date.parse(meta.generatedAt) - startOf(day)) / 60_000)
  const minutes = isToday ? Math.min(DAY_MINUTES, Math.max(1, elapsed)) : DAY_MINUTES
  const place = (country: CountryName | null) => country && country[language]
  const { busiestHour } = totals
  const hour = String(busiestHour?.hour).padStart(2, '0')
  const perMinute = totals.total / minutes
  const ratio = totals.medianFrp > 0 ? Math.round(totals.maxFrp / totals.medianFrp) : 0
  const listed = countries?.ranking.reduce((sum, { total }) => sum + total, 0) ?? 0
  const strongestPlace = countries && place(countries.strongest)
  // Sem o dado no dia, ou com um número pequeno demais para a frase, a curiosidade não entra.
  return [
    { value: format.power(totals.maxFrp), ...t.factMaxPower },
    { value: share(totals.weakest), ...t.factWeakest(WEAKEST_BELOW_MW) },
    countries && countries.count > 1 && { value: format.integer(countries.count), ...t.factCountries },
    { value: share(totals.night), ...t.factNight },
    { value: format.power(totals.medianFrp), ...t.factMedian },
    strongestPlace && { value: strongestPlace, name: true, ...t.factStrongestPlace(format.power(totals.maxFrp)) },
    totals.strongest !== 1 && { value: format.integer(totals.strongest), ...t.factStrongest(STRONGEST_FROM_MW) },
    countries && countries.count > countries.ranking.length && { value: share(listed), ...t.factTopFive },
    perMinute >= 0.1 && {
      value: perMinute < 10 ? format.decimal(perMinute) : format.integer(Math.round(perMinute)),
      ...t.factPerMinute(format.integer(minutes), isToday),
    },
    { value: share(totals.tropics), ...t.factTropics },
    totals.n20 !== 1 && { value: format.integer(totals.n20), ...t.factSatellites(format.integer(totals.n21)) },
    busiestHour && { value: `${hour}h UTC`, ...t.factBusiestHour(format.integer(busiestHour.total), hour) },
    countries && {
      value: format.latitude(countries.north.latitude),
      ...t.factNorth(place(countries.north.country)),
    },
    { value: share(totals.highConfidence), ...t.factConfidence },
    countries && countries.square.total > 1 && {
      value: format.integer(countries.square.total),
      ...t.factSquare(place(countries.square.country)),
    },
    { value: share(totals.south), ...t.factSouth },
    ratio >= 10 && { value: t.factTimes(format.integer(ratio)), ...t.factRatio(format.power(totals.maxFrp)) },
    { value: share(totals.west), ...t.factWest },
    countries && {
      value: format.latitude(countries.south.latitude),
      ...t.factSouthernmost(place(countries.south.country)),
    },
    countries && countries.outside > 1 && { value: format.integer(countries.outside), ...t.factOutside },
  ].filter((fact): fact is Fact => !!fact)
}
