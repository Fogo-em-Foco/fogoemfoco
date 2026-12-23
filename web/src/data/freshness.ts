// Idade do dado: conta a partir de quando o satélite registrou a última detecção
// (meta.lastDetectionAt), nunca de quando a resposta chegou ao navegador.
export const STALE_AFTER_HOURS = 3

export function isStale(lastDetection: Date, now: number): boolean {
  return now - lastDetection.getTime() > STALE_AFTER_HOURS * 3_600_000
}
