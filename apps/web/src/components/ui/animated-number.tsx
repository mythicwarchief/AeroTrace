import { useEffect, useRef, useState } from "react"
import { useReducedMotion } from "motion/react"

interface AnimatedNumberProps {
  value: number | null
  format?: (value: number) => string
  className?: string
}

/**
 * Subtle number transition for genuine value changes only.
 * Does not animate on initial static render when reduced motion is preferred,
 * and does not simulate live updates.
 */
export function AnimatedNumber({ value, format, className }: AnimatedNumberProps) {
  const reduceMotion = useReducedMotion()
  const [display, setDisplay] = useState<number | null>(value)
  const rafRef = useRef<number | null>(null)
  const fromRef = useRef<number | null>(value)

  useEffect(() => {
    if (value === null || fromRef.current === null || reduceMotion) {
      fromRef.current = value
      setDisplay(value)
      return
    }
    if (value === fromRef.current) return

    const start = performance.now()
    const from = fromRef.current
    const to = value
    const duration = 220

    const tick = (now: number) => {
      const t = Math.min(1, (now - start) / duration)
      const eased = 1 - Math.pow(1 - t, 3) // ease-out
      setDisplay(from + (to - from) * eased)
      if (t < 1) {
        rafRef.current = requestAnimationFrame(tick)
      } else {
        fromRef.current = to
        setDisplay(to)
      }
    }

    rafRef.current = requestAnimationFrame(tick)
    return () => {
      if (rafRef.current !== null) cancelAnimationFrame(rafRef.current)
    }
  }, [value, reduceMotion])

  if (display === null) return <span className={className}>—</span>
  const rounded = Math.round(display)
  return <span className={className}>{format ? format(rounded) : String(rounded)}</span>
}
