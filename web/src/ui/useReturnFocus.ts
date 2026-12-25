import { useEffect, type RefObject } from 'react'

/** Ao fechar o cartão, o foco volta para onde estava. Chamar antes do efeito que leva o foco ao cartão. */
export function useReturnFocus(card: RefObject<HTMLElement | null>) {
  useEffect(() => {
    const previous = document.activeElement
    const element = card.current
    return () => {
      // Se o foco já está em outro lugar (a barra dos dias fecha o cartão), ele fica lá.
      const active = document.activeElement
      if (active && active !== document.body && !element?.contains(active)) return
      if (!(previous instanceof HTMLElement)) return
      // O painel de onde a pessoa veio pode ter fechado: vale o ícone aberto ou o primeiro da fileira.
      const target = previous.isConnected
        ? previous
        : (document.querySelector<HTMLElement>('.menu [aria-expanded="true"]') ??
          document.querySelector<HTMLElement>('.menu button'))
      target?.focus()
    }
  }, [card])
}
