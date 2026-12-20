import { Moon, Sun, type LucideIcon } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";

import { useTheme } from "@/lib/theme-context";
import type { Theme } from "@/lib/theme-tokens";
import { cn } from "@/lib/utils";

interface ThemeToggleProps {
  className?: string;
  compact?: boolean;
}

const OPTIONS: { value: Theme; label: string; icon: LucideIcon }[] = [
  { value: "light", label: "Light", icon: Sun },
  { value: "dark", label: "Dark", icon: Moon },
];

/** Global light/dark theme control for the persistent navigation area. */
export function ThemeToggle({ className, compact = false }: ThemeToggleProps) {
  const { theme, setTheme } = useTheme();
  const reduceMotion = useReducedMotion();

  return (
    <div
      role="group"
      aria-label="Theme"
      title="Switch colour theme"
      data-testid="theme-toggle"
      className={cn(
        "inline-flex items-center gap-1 rounded-md border border-[var(--app-control-dark-border)] bg-[var(--app-control-dark)] p-0.5",
        className,
      )}
    >
      {OPTIONS.map(({ value, label, icon: Icon }) => {
        const active = theme === value;
        return (
          <button
            key={value}
            type="button"
            onClick={() => setTheme(value)}
            aria-pressed={active}
            aria-label={`Use ${label.toLowerCase()} theme`}
            title={`${label} theme`}
            className={cn(
              "press-feedback relative inline-flex min-h-8 items-center justify-center gap-1.5 rounded-[5px] px-2 text-[11px] font-medium transition-colors duration-150 ease-out",
              "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--app-accent-bright)]",
              active
                ? "text-[var(--app-sidebar-text)]"
                : "text-[var(--app-control-dark-muted)] hover:text-[var(--app-sidebar-text)]",
              compact ? "min-w-9" : "flex-1",
            )}
          >
            {active ? (
              <motion.span
                layoutId={reduceMotion ? undefined : `theme-toggle-pill-${compact ? "mobile" : "sidebar"}`}
                className="absolute inset-0 rounded-[5px] border border-[var(--app-sidebar-active-border)] bg-[linear-gradient(135deg,var(--app-sidebar-active-from),var(--app-sidebar-active-to))] shadow-[0_1px_2px_var(--app-shadow-soft)]"
                transition={
                  reduceMotion
                    ? { duration: 0 }
                    : { type: "spring", stiffness: 500, damping: 38, mass: 0.7 }
                }
                aria-hidden="true"
              />
            ) : null}
            <span className="relative z-10 inline-flex items-center gap-1.5">
              <Icon
                className={cn(
                  "size-3.5 transition-transform duration-200",
                  active ? "scale-100" : "scale-[0.98]",
                )}
                aria-hidden="true"
              />
              {compact ? <span className="sr-only">{label}</span> : label}
            </span>
          </button>
        );
      })}
    </div>
  );
}
