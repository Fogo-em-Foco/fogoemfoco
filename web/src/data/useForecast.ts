import { useState } from 'react'
import { fetchForecast } from './api'
import { coversDay, type Forecast } from './forecast'
import { useLayer, type LayerState } from './useLayer'
import { useMinute } from './useToday'

export type ForecastState = LayerState<Forecast>

/** Uma previsão guardada não muda: depois de recebida, o dia não é pedido de novo. */
function rememberingFetcher() {
  const stored = new Map<string, Forecast>()
  return async (key: string, signal: AbortSignal) => {
    const day = key.slice(0, 10)
    const forecast = stored.get(day) ?? (await fetchForecast(day, signal))
    if (forecast.bands) stored.set(day, forecast)
    return forecast
  }
}

/** A previsão de um dia UTC. A de hoje sai de manhã: enquanto falta, um pedido novo a cada hora cheia. */
export function useForecast(day: string | null, isToday: boolean, on: boolean) {
  const [fetchDay] = useState(rememberingFetcher)
  const hour = new Date(useMinute()).getUTCHours()
  return useLayer(day && (isToday ? `${day} ${hour}` : day), isToday, on, fetchDay, coversDay)
}
