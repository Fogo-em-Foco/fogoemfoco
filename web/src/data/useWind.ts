import { fetchWind } from './api'
import { useLayer, type LayerState } from './useLayer'
import { useMinute } from './useToday'
import { coversNow, windHour, type WindField } from './wind'

const PAST = ' (passado)'
const fetchHour = (key: string, signal: AbortSignal) => fetchWind(key.replace(PAST, ''), signal)

export type WindState = LayerState<WindField>

/** Vento da hora atual, trocado a cada hora com a página aberta, ou o das 12:00 UTC de um dia passado. */
export function useWind(day: string | null, isToday: boolean, on: boolean) {
  const minute = useMinute()
  // O meio-dia visto hoje é previsão; visto no dia seguinte, vem da rodada das 12:00: são pedidos diferentes.
  const key = day && windHour(day, isToday, minute) + (isToday ? '' : PAST)
  return useLayer(key, isToday, on, fetchHour, coversNow)
}
