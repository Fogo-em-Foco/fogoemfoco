import { dayOf, shiftDay } from './day'

/** ``bands`` nulo: não há previsão guardada desse dia. Os números são cantos de hexágonos em milésimos
    de grau (longitude, latitude), cada um como a diferença para o anterior. */
export type ForecastResponse = { date: string; weatherRun: string | null; bands: number[][] | null }

/** O que foi pedido: a página do dia ``page``, ``ahead`` dias à frente. */
export type ForecastRequest = { page: string; ahead: number }

type Ring = [number, number][]
/** ``bands``: os hexágonos de cada faixa da legenda, na mesma ordem. */
export type Forecast = ForecastRequest &
  ({ date: string; weatherRun: string; bands: Ring[][] } | { date: string; weatherRun: null; bands: null })

/** Quantos dias depois do dia da página: amanhã e os dois seguintes (DEC-045). */
export const DAYS_AHEAD = [1, 2, 3]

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

export function decodeForecast({ date, weatherRun, bands }: ForecastResponse, asked: ForecastRequest): Forecast {
  if (!bands || !weatherRun) return { ...asked, date, weatherRun: null, bands: null }
  if (bands.length !== FORECAST_BANDS.length) throw new Error('previsão com outras faixas')
  return { ...asked, date, weatherRun, bands: bands.map(rings) }
}

/** A hora UTC em que as previsões da página de hoje já saíram, se saíram: o job roda entre 07:00 e 08:00. */
export const FORECAST_OUT_BY_HOUR = 8

/** Feita com os dados mais novos que a página pode ter. Antes de ela sair, a API devolve a do dia anterior. */
export const isNewest = ({ page, weatherRun }: Forecast) => weatherRun?.slice(0, 10) === shiftDay(page, -1)

/** A que está na tela só continua valendo se for a mesma escolha, vista do dia de agora. */
export const coversDay = DAYS_AHEAD.map(
  (ahead) => (forecast: Forecast, now: number) =>
    forecast.bands !== null && forecast.ahead === ahead && forecast.page === dayOf(now),
)
