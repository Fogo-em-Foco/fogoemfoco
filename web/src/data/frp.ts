// FRP (fire radiative power, MW) é medido por detecção pela fonte.
// Nunca chamar de severidade, risco ou tamanho do incêndio.
export type FrpBand = {
  min: number
  color: string
  radius: number
  label: string
}

export const FRP_BANDS: FrpBand[] = [
  { min: 0, color: '#FFC24D', radius: 2.4, label: '< 5' },
  { min: 5, color: '#FF8A3D', radius: 3.2, label: '5–15' },
  { min: 15, color: '#FF5A2D', radius: 4.2, label: '15–50' },
  { min: 50, color: '#E8321E', radius: 5.6, label: '50–150' },
  { min: 150, color: '#A8180C', radius: 7.5, label: '> 150' },
]

export function frpBand(frp: number): FrpBand {
  let band = FRP_BANDS[0]
  for (const candidate of FRP_BANDS) {
    if (frp >= candidate.min) band = candidate
  }
  return band
}

/** Expressão do MapLibre: cor por faixa de FRP. */
export const FRP_COLOR_EXPRESSION = [
  'step',
  ['coalesce', ['get', 'frp'], 0],
  FRP_BANDS[0].color,
  5,
  FRP_BANDS[1].color,
  15,
  FRP_BANDS[2].color,
  50,
  FRP_BANDS[3].color,
  150,
  FRP_BANDS[4].color,
] as const

/** Expressão do MapLibre: raio por faixa de FRP. */
export const FRP_RADIUS_EXPRESSION = [
  'step',
  ['coalesce', ['get', 'frp'], 0],
  FRP_BANDS[0].radius,
  5,
  FRP_BANDS[1].radius,
  15,
  FRP_BANDS[2].radius,
  50,
  FRP_BANDS[3].radius,
  150,
  FRP_BANDS[4].radius,
] as const
