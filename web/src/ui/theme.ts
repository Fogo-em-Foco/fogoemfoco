import { useState } from 'react'

export type Theme = 'dark' | 'light'
const KEY = 'theme'

/** Escuro, até a pessoa escolher o claro. A escolha fica só neste navegador. */
function savedTheme(): Theme {
  try {
    return localStorage.getItem(KEY) === 'light' ? 'light' : 'dark'
  } catch {
    // Armazenamento bloqueado: vale o padrão.
    return 'dark'
  }
}

function apply(theme: Theme) {
  document.documentElement.dataset.theme = theme
}

/** Antes de desenhar a página, para ela não piscar na outra cor. */
export function applySavedTheme() {
  apply(savedTheme())
}

export function useTheme(): [Theme, () => void] {
  // O tema em uso, e não o salvo: com o armazenamento bloqueado, os dois podem ser diferentes.
  const [theme, setTheme] = useState<Theme>(() => (document.documentElement.dataset.theme === 'light' ? 'light' : 'dark'))
  return [
    theme,
    () => {
      const next = theme === 'dark' ? 'light' : 'dark'
      setTheme(next)
      apply(next)
      try {
        localStorage.setItem(KEY, next)
      } catch {
        // Sem armazenamento, a escolha vale só até recarregar.
      }
    },
  ]
}
