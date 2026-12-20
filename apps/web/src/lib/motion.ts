import type { Transition } from "motion/react";

export const MOTION = {
  duration: {
    press: 0.14,
    hover: 0.18,
    ui: 0.2,
    panel: 0.28,
  },
  easeOut: [0.2, 0.8, 0.2, 1] as const,
  easeInOut: [0.4, 0, 0.2, 1] as const,
} as const;

export const springSnappy: Transition = { type: "spring", stiffness: 520, damping: 34, mass: 0.7 };
export const springSoft: Transition = { type: "spring", stiffness: 320, damping: 28, mass: 0.8 };
export const springSettle: Transition = { type: "spring", stiffness: 420, damping: 32, mass: 0.75 };

export const fadeSlide = {
  initial: { opacity: 0, y: 6 },
  animate: { opacity: 1, y: 0 },
  exit: { opacity: 0, y: -4 },
};

export function pressProps(reduceMotion: boolean | null) {
  if (reduceMotion) return {};
  return {
    whileTap: { scale: 0.985, y: 0.5 },
    whileHover: { y: -1 },
    transition: springSnappy,
  } as const;
}

export function pressScaleOnly(reduceMotion: boolean | null) {
  if (reduceMotion) return {};
  return {
    whileTap: { scale: 0.97 },
    transition: springSnappy,
  } as const;
}
