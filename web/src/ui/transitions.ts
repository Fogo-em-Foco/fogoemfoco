import { useEffect, useState } from 'react'

// A mesma duração de panel-out no CSS.
const LEAVE_MS = 160

/** O valor na tela: ao virar null, o último fica mais um instante, para sair com transição. */
export function useLeaving<T>(value: T | null): T | null {
  const [shown, setShown] = useState(value)
  if (value !== null && value !== shown) setShown(value)

  // Por tempo, e não pelo fim da animação: se ela não rodar, o painel sai do mesmo jeito.
  useEffect(() => {
    if (value !== null || shown === null) return
    const timer = window.setTimeout(() => setShown(null), LEAVE_MS)
    return () => window.clearTimeout(timer)
  }, [value, shown])

  return shown
}

// Um pouco mais que a entrada do painel (panel-in no CSS).
const SETTLE_MS = 220

/** O valor depois que ele para de mudar. Mover o globo é pesado e travaria a transição do painel. */
export function useSettled<T>(value: T): T {
  const [settled, setSettled] = useState(value)
  useEffect(() => {
    const timer = window.setTimeout(() => setSettled(value), SETTLE_MS)
    return () => window.clearTimeout(timer)
  }, [value])
  return settled
}
