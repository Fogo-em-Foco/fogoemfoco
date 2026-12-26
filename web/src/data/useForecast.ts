import { useState } from 'react'
import { fetchForecast } from './api'
import { coversDay, isNewest, type Forecast } from './forecast'
import { useLayer, type LayerState } from './useLayer'
import { useMinute } from './useToday'

export type ForecastState = LayerState<Forecast>

/** Uma previsão guardada não muda: depois que chega a mais nova, ela não é pedida de novo. */
function rememberingFetcher() {
  const stored = new Map<string, Forecast>()
  return async (key: string, signal: AbortSignal) => {
    const [page, ahead] = key.split(' ')
    const choice = `${page} ${ahead}`
    const forecast = stored.get(choice) ?? (await fetchForecast({ page, ahead: Number(ahead) }, signal))
    if (isNewest(forecast)) stored.set(choice, forecast)
    return forecast
  }
}

/** A previsão de ``ahead`` dias depois do dia UTC da página. As da página de hoje saem de manhã: enquanto
    faltam, um pedido novo a cada hora cheia. */
export function useForecast(day: string | null, isToday: boolean, ahead: number, on: boolean) {
  const [fetchChoice] = useState(rememberingFetcher)
  const hour = new Date(useMinute()).getUTCHours()
  return useLayer(day && `${day} ${ahead}${isToday ? ` ${hour}` : ''}`, isToday, on, fetchChoice, coversDay[ahead - 1])
}
