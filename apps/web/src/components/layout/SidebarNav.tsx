import { Activity, BookOpen, FlaskConical, LayoutDashboard, Radio, Search, Wind, type LucideIcon } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";

import { ModeToggle } from "@/components/layout/ModeToggle";
import { ThemeToggle } from "@/components/layout/ThemeToggle";
import type { LiveConnectionStatus } from "@/components/layout/ModeToggle";
import type { ApiMode } from "@/lib/api-client";
import type { AppSection } from "@/types/navigation";
import { SECTIONS } from "@/types/navigation";
import { cn } from "@/lib/utils";

const ICONS: Record<AppSection, LucideIcon> = {
  overview: LayoutDashboard,
  investigation: Search,
  findings: Activity,
  evidence: BookOpen,
};

interface SidebarNavProps {
  section: AppSection;
  onSectionChange: (section: AppSection) => void;
  mode: ApiMode;
  onModeChange: (mode: ApiMode) => void;
  liveStatus: LiveConnectionStatus;
  onRefresh?: () => void;
  refreshing?: boolean;
  apiOrigin?: string;
  /** Workspace context (only pass values that are actually known). */
  contextRegion?: string;
  contextPollutant?: string;
}

export function SidebarNav({
  section,
  onSectionChange,
  mode,
  onModeChange,
  liveStatus,
  onRefresh,
  refreshing,
  apiOrigin,
  contextRegion,
  contextPollutant,
}: SidebarNavProps) {
  const reduceMotion = useReducedMotion();
  const modeLabel = mode === "demo" ? "Demo" : "Live";

  return (
    <aside className="sidebar-surface hidden w-[268px] shrink-0 border-r border-[var(--app-sidebar-border)] lg:flex lg:h-full lg:flex-col lg:overflow-hidden">
      {/* Brand + mode/theme controls (persistent top) */}
      <div className="shrink-0 border-b border-[var(--app-sidebar-border)] px-5 pb-4 pt-5">
        <div className="flex items-center gap-3">
          <div className="relative flex size-10 items-center justify-center rounded-xl bg-[linear-gradient(135deg,var(--app-accent-brand)_0%,var(--app-teal-glow)_100%)] text-[var(--app-primary-foreground)] shadow-[0_8px_20px_var(--app-shadow-teal)]">
            <Wind className="size-5" aria-hidden="true" />
            <span className="absolute -right-0.5 -top-0.5 size-2.5 rounded-full border-2 border-[var(--app-navy)] bg-[var(--app-sidebar-status-success)]" aria-hidden="true" />
          </div>
          <div className="min-w-0">
            <p className="text-[16px] font-semibold tracking-[-0.01em] text-[var(--app-sidebar-text)]">AeroTrace</p>
            <p className="text-[11px] text-[var(--app-sidebar-muted)]">Atmospheric investigation</p>
          </div>
        </div>

        <div className="mt-5">
          <p className="mb-2 flex items-center gap-2 text-[10px] font-semibold uppercase tracking-[0.16em] text-[var(--app-sidebar-label)]">
            <span className="inline-block size-1 rounded-full bg-[var(--app-teal-glow)]" aria-hidden="true" />
            Data mode
          </p>
          <ModeToggle
            mode={mode}
            onModeChange={onModeChange}
            onRefresh={onRefresh}
            refreshing={refreshing}
            apiOrigin={apiOrigin}
            liveStatus={liveStatus}
            tone="dark"
            className="w-full"
          />
          <p className="mt-2 text-[10px] leading-4 text-[var(--app-sidebar-muted)]">
            {mode === "demo" ? "Synthetic demo fixture (not live data)." : "Live API responses only."}
          </p>
        </div>

        <div className="mt-4">
          <p className="mb-2 text-[10px] font-semibold uppercase tracking-[0.16em] text-[var(--app-sidebar-label)]">
            Appearance
          </p>
          <ThemeToggle className="w-full" />
        </div>
      </div>

      {/* Navigation (scrollable middle if needed) */}
      <div className="scrollbar-thin min-h-0 flex-1 overflow-y-auto px-3 py-4">
        <p className="px-2 pb-2 text-[10px] font-semibold uppercase tracking-[0.16em] text-[var(--app-sidebar-label)]">
          Workspace
        </p>
        <nav aria-label="Primary" className="flex flex-col gap-1">
          {SECTIONS.map((item) => {
            const Icon = ICONS[item.id];
            const active = item.id === section;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => onSectionChange(item.id)}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "group relative flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-left text-[13px] transition-colors duration-150",
                  "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--app-accent-bright)]",
                  active
                    ? "text-[var(--app-sidebar-text)]"
                    : "text-[var(--app-sidebar-nav)] hover:bg-[var(--app-sidebar-glass)] hover:text-[var(--app-sidebar-text)]",
                )}
              >
                {active ? (
                  <motion.span
                    layoutId={reduceMotion ? undefined : "sidebar-active"}
                    className="sidebar-active-surface absolute inset-0 rounded-lg"
                    transition={reduceMotion ? { duration: 0 } : { type: "spring", stiffness: 420, damping: 34, mass: 0.7 }}
                    aria-hidden="true"
                  />
                ) : null}
                <span className="relative z-10 flex min-w-0 flex-1 items-center gap-3">
                  <span className={cn(
                    "flex size-7 items-center justify-center rounded-md border transition-colors duration-150",
                    active
                      ? "border-[var(--app-sidebar-icon-border)] bg-[var(--app-sidebar-icon-bg)] text-[var(--app-accent-bright)]"
                      : "border-transparent bg-[var(--app-sidebar-glass)] text-[var(--app-sidebar-muted)] group-hover:bg-[var(--app-sidebar-glass-strong)] group-hover:text-[var(--app-sidebar-nav-hover)]",
                  )}>
                    <Icon className="size-4 shrink-0" aria-hidden="true" />
                  </span>
                  <span className="min-w-0 flex-1">{item.label}</span>
                  <span className={cn("h-4 w-1 rounded-full transition-all duration-200", active ? "bg-[var(--app-teal-glow)] opacity-100" : "bg-transparent opacity-0")} aria-hidden="true" />
                </span>
              </button>
            );
          })}
        </nav>

        <div className="mt-5 rounded-xl border border-[var(--app-sidebar-border-soft)] bg-[var(--app-sidebar-panel)] p-3">
          <p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-[var(--app-sidebar-label)]">Workspace context</p>
          <dl className="mt-2 space-y-1.5 text-[11px]">
            <div className="flex items-center justify-between gap-3">
              <dt className="text-[var(--app-sidebar-muted)]">Region</dt>
              <dd className="font-medium text-[var(--app-sidebar-text)]">{contextRegion ?? "Delhi-NCR"}</dd>
            </div>
            <div className="flex items-center justify-between gap-3">
              <dt className="text-[var(--app-sidebar-muted)]">Pollutant</dt>
              <dd className="font-medium text-[var(--app-sidebar-text)]">{contextPollutant ?? "PM2.5"}</dd>
            </div>
            <div className="flex items-center justify-between gap-3">
              <dt className="text-[var(--app-sidebar-muted)]">Mode</dt>
              <dd className="inline-flex items-center gap-1.5 font-medium text-[var(--app-sidebar-text)]">
                {mode === "demo" ? <FlaskConical className="size-3 text-[var(--app-accent-bright)]" aria-hidden="true" /> : <Radio className="size-3 text-[var(--app-accent-bright)]" aria-hidden="true" />}
                {modeLabel}
              </dd>
            </div>
          </dl>
        </div>
      </div>

      {/* Bottom status (persistent) */}
      <div className="shrink-0 border-t border-[var(--app-sidebar-border)] px-4 py-4">
        <div className="flex items-center gap-2 text-[11px] text-[var(--app-sidebar-muted)]">
          <span className={cn(
            "size-2 rounded-full",
            mode === "demo"
              ? "bg-[var(--app-accent-bright)]"
              : liveStatus === "connected"
                ? "bg-[var(--app-sidebar-status-success)]"
                : liveStatus === "error"
                  ? "bg-[var(--app-sidebar-status-error)]"
                  : liveStatus === "partial"
                    ? "bg-[var(--app-sidebar-status-warning)]"
                    : "bg-[var(--app-sidebar-muted)]",
          )} aria-hidden="true" />
          <span className="font-medium text-[var(--app-sidebar-text)]">{mode === "demo" ? "Demo workspace" : "Live workspace"}</span>
        </div>
        <p className="mt-2 text-[10px] leading-4 text-[var(--app-sidebar-label)]">
          {mode === "demo" ? "Static synthetic fixture for review." : "Metadata-only live API connection."}
        </p>
      </div>
    </aside>
  );
}

interface MobileSectionNavProps {
  section: AppSection;
  onSectionChange: (section: AppSection) => void;
  mode: ApiMode;
  onModeChange: (mode: ApiMode) => void;
  liveStatus: LiveConnectionStatus;
  onRefresh?: () => void;
  refreshing?: boolean;
  apiOrigin?: string;
}

export function MobileSectionNav({ section, onSectionChange, mode, onModeChange, liveStatus, onRefresh, refreshing, apiOrigin }: MobileSectionNavProps) {
  const reduceMotion = useReducedMotion();
  return (
    <div className="mobile-nav-surface sticky top-0 z-40 border-b backdrop-blur lg:hidden">
      <div className="flex items-center justify-between gap-2 px-4 py-3">
        <div className="flex min-w-0 items-center gap-2.5">
          <div className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-[linear-gradient(135deg,var(--app-accent-brand)_0%,var(--app-teal-glow)_100%)] text-[var(--app-primary-foreground)]">
            <Wind className="size-4" aria-hidden="true" />
          </div>
          <div className="min-w-0">
            <p className="truncate text-[14px] font-semibold text-[var(--app-sidebar-text)]">AeroTrace</p>
            <p className="truncate text-[10px] text-[var(--app-sidebar-muted)]">Atmospheric investigation</p>
          </div>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          <ModeToggle
            mode={mode}
            onModeChange={onModeChange}
            onRefresh={onRefresh}
            refreshing={refreshing}
            apiOrigin={apiOrigin}
            liveStatus={liveStatus}
            tone="dark"
          />
          <ThemeToggle compact />
        </div>
      </div>
      <nav aria-label="Primary" className="flex gap-1 overflow-x-auto px-4 pb-2">
        {SECTIONS.map((item) => {
          const Icon = ICONS[item.id];
          const active = item.id === section;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => onSectionChange(item.id)}
              aria-current={active ? "page" : undefined}
              className={cn(
                "press-feedback relative inline-flex shrink-0 items-center gap-1.5 rounded-md px-3 py-2 text-[12px] font-medium transition-colors duration-150",
                "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--app-accent-bright)]",
                active
                  ? "text-[var(--app-sidebar-text)]"
                  : "text-[var(--app-sidebar-nav)] hover:bg-[var(--app-sidebar-glass)] hover:text-[var(--app-sidebar-text)]",
              )}
            >
              {active ? (
                <motion.span
                  layoutId={reduceMotion ? undefined : "mobile-nav-active"}
                  className="sidebar-active-surface absolute inset-0 rounded-md"
                  transition={reduceMotion ? { duration: 0 } : { type: "spring", stiffness: 420, damping: 34, mass: 0.7 }}
                  aria-hidden="true"
                />
              ) : null}
              <Icon className="relative z-10 size-3.5" aria-hidden="true" />
              <span className="relative z-10">{item.label}</span>
            </button>
          );
        })}
      </nav>
    </div>
  );
}
