import { useSyncExternalStore } from 'react'

/** Telas estreitas ou baixas (celular deitado): a fileira de ícones vira uma barra embaixo. */
export const COMPACT_QUERY = '(max-width: 760px), (max-height: 500px)'

export const REDUCED_MOTION_QUERY = '(prefers-reduced-motion: reduce)'

export function useMediaQuery(query: string): boolean {
  return useSyncExternalStore(
    (onChange) => {
      const media = window.matchMedia(query)
      media.addEventListener('change', onChange)
      return () => media.removeEventListener('change', onChange)
    },
    () => window.matchMedia(query).matches,
  )
}
