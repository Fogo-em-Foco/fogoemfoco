import { dayOf } from './day'

/** ``bands`` nulo: não há previsão guardada desse dia. Os números são cantos de hexágonos em milésimos
    de grau (longitude, latitude), cada um como a diferença para o anterior. */
export type ForecastResponse = { date: string; weatherRun: string | null; bands: number[][] | null }

type Ring = [number, number][]
/** ``bands``: os hexágonos de cada faixa da legenda, na mesma ordem. */
export type Forecast = { date: string; weatherRun: string; bands: Ring[][] } | { date: string; weatherRun: null; bands: null }

/** As faixas de chance da DEC-044: quanto mais claro, maior a chance. Abaixo de 10%, sem cor. */
export const FORECAST_BANDS = [
  { label: '10–25%', color: '#7a5cc8' },
  { label: '25–50%', color: '#a481ea' },
  { label: '50–75%', color: '#cdb2ff' },
  { label: '> 75%', color: '#f3eaff' },
]

/** Até o teste final (DEC-041), só no endereço de teste e no computador de quem desenvolve. */
export const FORECAST_ON_SITE: boolean = import.meta.env.VITE_FORECAST_LAYER === 'on'

const CORNERS = 6

function rings(numbers: number[]): Ring[] {
  const found: Ring[] = []
  let [lon, lat] = [0, 0]
  for (let start = 0; start < numbers.length; start += CORNERS * 2) {
    const ring: Ring = []
    for (let corner = start; corner < start + CORNERS * 2; corner += 2) {
      lon += numbers[corner]
      lat += numbers[corner + 1]
      ring.push([lon / 1000, lat / 1000])
    }
    ring.push(ring[0])
    found.push(ring)
  }
  return found
}

export function decodeForecast({ date, weatherRun, bands }: ForecastResponse): Forecast {
  if (!bands || !weatherRun) return { date, weatherRun: null, bands: null }
  if (bands.length !== FORECAST_BANDS.length) throw new Error('previsão com outras faixas')
  return { date, weatherRun, bands: bands.map(rings) }
}

/** A hora UTC em que a previsão de hoje já saiu, se saiu: o job roda entre 07:00 e 08:00. */
export const FORECAST_OUT_BY_HOUR = 8

/** A que está na tela só continua valendo se for a do dia de agora. */
export const coversDay = (forecast: Forecast, now: number) => forecast.bands !== null && forecast.date === dayOf(now)
