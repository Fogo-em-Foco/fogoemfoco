import { FRP_BANDS } from './frp'
import type { Hotspot } from './types'

/** Números das curiosidades, contados só nas detecções que estão na tela. */
export type DataFacts = {
  total: number
  maxFrp: number
  medianFrp: number
  weakest: number
  strongest: number
  night: number
  highConfidence: number
  south: number
  west: number
  tropics: number
  n20: number
  n21: number
  /** A hora UTC com mais detecções; ``null`` se houver empate ou uma detecção só. */
  busiestHour: { hour: number; total: number } | null
}

export const WEAKEST_BELOW_MW = FRP_BANDS[1].min
export const STRONGEST_FROM_MW = FRP_BANDS[FRP_BANDS.length - 1].min
/** Latitude dos trópicos de Câncer e de Capricórnio. */
const TROPIC = 23.436

export function computeFacts(hotspots: Hotspot[]): DataFacts | null {
  if (hotspots.length === 0) return null
  const facts = {
    maxFrp: 0,
    weakest: 0,
    strongest: 0,
    night: 0,
    highConfidence: 0,
    south: 0,
    west: 0,
    tropics: 0,
    n20: 0,
    n21: 0,
  }
  const hours = new Array<number>(24).fill(0)
  // Uma passada só, sem Math.max(...lista): com ~100 mil pontos, o spread estoura a pilha.
  const powers = new Float64Array(hotspots.length)
  hotspots.forEach(({ properties, geometry }, index) => {
    const { frp } = properties
    const [longitude, latitude] = geometry.coordinates
    powers[index] = frp
    facts.maxFrp = Math.max(facts.maxFrp, frp)
    if (frp < WEAKEST_BELOW_MW) facts.weakest += 1
    if (frp >= STRONGEST_FROM_MW) facts.strongest += 1
    if (properties.dayNight === 'N') facts.night += 1
    if (properties.confidence === 'h') facts.highConfidence += 1
    if (latitude < 0) facts.south += 1
    if (longitude < 0) facts.west += 1
    if (Math.abs(latitude) <= TROPIC) facts.tropics += 1
    if (properties.satellite === 'N20') facts.n20 += 1
    else facts.n21 += 1
    // "2026-12-22T21:54:00Z": a hora já vem em UTC.
    hours[Number(properties.acquiredAt.slice(11, 13))] += 1
  })
  powers.sort()
  const middle = powers.length >> 1
  const medianFrp = powers.length % 2 ? powers[middle] : (powers[middle - 1] + powers[middle]) / 2
  const most = Math.max(...hours)
  const busiestHour =
    most > 1 && hours.filter((total) => total === most).length === 1 ? { hour: hours.indexOf(most), total: most } : null
  return { total: hotspots.length, medianFrp, ...facts, busiestHour }
}
