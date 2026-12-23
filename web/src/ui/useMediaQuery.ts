import { useSyncExternalStore } from 'react'

/** Telas estreitas ou baixas (celular deitado): a sidebar vira um painel sobre o globo. */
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
