import { useEffect, useRef, useState } from 'react'
import { DAYS_SHOWN, daysBetween, pathForDay, shiftDay, type Selection } from '../data/day'
import { useLanguage } from '../i18n/language'
import { navigate } from '../navigation'

const LAST = DAYS_SHOWN - 1
// Com as setas, espera a pessoa parar: cada tecla não vira um pedido nem um passo do Voltar.
const KEYBOARD_PAUSE_MS = 500

/** Hoje fica sempre na ponta direita. A data acompanha o arraste; os dados só carregam ao soltar. */
export function Timeline({ selection, today }: { selection: Selection; today: string }) {
  const { language, t, format } = useLanguage()
  const chosen = selection.kind === 'day' ? selection.day : null
  // from: o dia de onde o arraste saiu. Outra navegação (Voltar, "Ver hoje") vale mais que ele.
  const [preview, setPreview] = useState<{ from: string | null; day: string } | null>(null)
  const inputRef = useRef<HTMLInputElement>(null)
  const shown = preview && preview.from === chosen ? preview.day : chosen
  const position = shown ? LAST - daysBetween(shown, today) : LAST

  // O que a pausa do teclado encontra ao terminar: idioma e meia-noite podem ter mudado.
  const pending = useRef(preview)
  const latest = useRef({ language, today, chosen })
  useEffect(() => {
    latest.current = { language, today, chosen }
  }, [language, today, chosen])

  function drag(position: number) {
    pending.current = { from: chosen, day: shiftDay(today, position - LAST) }
    setPreview(pending.current)
  }

  // O evento nativo "change" só dispara ao soltar; o onChange do React dispara a cada passo.
  useEffect(() => {
    const input = inputRef.current!
    let timer: number | undefined
    let keyboard = false
    const commit = () => {
      const { language, today, chosen } = latest.current
      const target = pending.current
      pending.current = null
      setPreview(null)
      if (target && target.from === chosen) navigate(pathForDay(language, target.day, today))
    }
    const onKey = () => (keyboard = true)
    const onPointer = () => {
      keyboard = false
      window.clearTimeout(timer)
    }
    // Clicar na barra sem mover não gera "change": o dia que o teclado deixou pendente entra aqui.
    const onRelease = () => {
      if (pending.current) commit()
    }
    const onChange = () => {
      window.clearTimeout(timer)
      if (keyboard) timer = window.setTimeout(commit, KEYBOARD_PAUSE_MS)
      else commit()
    }
    input.addEventListener('keydown', onKey)
    input.addEventListener('pointerdown', onPointer)
    input.addEventListener('pointerup', onRelease)
    input.addEventListener('change', onChange)
    return () => {
      window.clearTimeout(timer)
      // O painel fechou durante a pausa do teclado: o dia escolhido vale mesmo assim.
      const target = pending.current
      pending.current = null
      if (keyboard && target && target.from === latest.current.chosen) {
        navigate(pathForDay(latest.current.language, target.day, latest.current.today))
      }
      input.removeEventListener('keydown', onKey)
      input.removeEventListener('pointerdown', onPointer)
      input.removeEventListener('pointerup', onRelease)
      input.removeEventListener('change', onChange)
    }
  }, [])

  const spoken = shown === today ? `${t.today}, ${format.day(today)}` : shown ? format.day(shown) : t[selection.kind === 'invalid' ? 'invalidTitle' : 'outOfRangeTitle']
  return (
    <section className="timeline">
      <div className="timeline-header">
        <h2 className="block-title">{t.dayTitle}</h2>
        <p className="timeline-day">{shown === today ? t.today : shown && format.day(shown)}</p>
      </div>
      <input
        ref={inputRef}
        type="range"
        min={0}
        max={LAST}
        step={1}
        value={position}
        onChange={(event) => drag(Number(event.target.value))}
        aria-label={t.chooseDay}
        aria-valuetext={spoken}
      />
      <p className="timeline-ends" aria-hidden="true">
        <span>{format.shortDay(shiftDay(today, -LAST))}</span>
        <span>{t.today}</span>
      </p>
    </section>
  )
}
