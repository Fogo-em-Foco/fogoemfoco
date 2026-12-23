import { useEffect, type RefObject } from 'react'

const isVisible = (element: Element) => getComputedStyle(element).visibility !== 'hidden'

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
      // O botão da sidebar pode ter sumido enquanto o cartão estava aberto: vale o que ficou no lugar.
      const target = isVisible(previous)
        ? previous
        : [...document.querySelectorAll<HTMLElement>('[aria-controls="sidebar"]')].find(isVisible)
      target?.focus()
    }
  }, [card])
}
