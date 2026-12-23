import { useSyncExternalStore } from 'react'
import { dayOf } from './day'

const CHECK_MS = 15_000

function subscribe(onChange: () => void) {
  const timer = window.setInterval(onChange, CHECK_MS)
  return () => window.clearInterval(timer)
}

/** O minuto atual, em milissegundos. */
export function useMinute(): number {
  return useSyncExternalStore(subscribe, () => Math.floor(Date.now() / 60_000) * 60_000)
}

/** O dia UTC atual: com a página aberta, muda sozinho às 00:00 UTC. */
export function useToday(): string {
  return useSyncExternalStore(subscribe, () => dayOf(Date.now()))
}
