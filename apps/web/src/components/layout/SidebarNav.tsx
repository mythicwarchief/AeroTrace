import { Activity, BookOpen, FlaskConical, LayoutDashboard, Radio, Search, Wind, type LucideIcon } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";

import { ModeToggle } from "@/components/layout/ModeToggle";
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
    <aside className="hidden w-[268px] shrink-0 border-r border-[#1e3f5e] bg-[linear-gradient(180deg,#0d2440_0%,#143756_52%,#163d5d_100%)] text-[#e7f1f8] lg:flex lg:h-full lg:flex-col lg:overflow-hidden">
      {/* Brand + mode (persistent top) */}
      <div className="shrink-0 border-b border-[#234a67] px-5 pb-4 pt-5">
        <div className="flex items-center gap-3">
          <div className="relative flex size-10 items-center justify-center rounded-xl bg-[linear-gradient(135deg,#1f7a8c_0%,#2ec4b6_100%)] text-white shadow-[0_8px_20px_rgba(31,122,140,0.35)]">
            <Wind className="size-5" aria-hidden="true" />
            <span className="absolute -right-0.5 -top-0.5 size-2.5 rounded-full border-2 border-[#102a43] bg-[#7fbf3f]" aria-hidden="true" />
          </div>
          <div className="min-w-0">
            <p className="text-[16px] font-semibold tracking-[-0.01em] text-white">AeroTrace</p>
            <p className="text-[11px] text-[#9fc2d8]">Atmospheric investigation</p>
          </div>
        </div>

        <div className="mt-5">
          <p className="mb-2 flex items-center gap-2 text-[10px] font-semibold uppercase tracking-[0.16em] text-[#7fa6c2]">
            <span className="inline-block size-1 rounded-full bg-[#2ec4b6]" aria-hidden="true" />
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
          <p className="mt-2 text-[10px] leading-4 text-[#89aeca]">
            {mode === "demo" ? "Synthetic demo fixture (not live data)." : "Live API responses only."}
          </p>
        </div>
      </div>

      {/* Navigation (scrollable middle if needed) */}
      <div className="min-h-0 flex-1 overflow-y-auto px-3 py-4">
        <p className="px-2 pb-2 text-[10px] font-semibold uppercase tracking-[0.16em] text-[#7fa6c2]">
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
                  "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#7fd7e3]",
                  active ? "text-white" : "text-[#bfd3e3] hover:bg-white/[0.06] hover:text-white",
                )}
              >
                {active ? (
                  <motion.span
                    layoutId={reduceMotion ? undefined : "sidebar-active"}
                    className="absolute inset-0 rounded-lg border border-[#3a8fa0]/60 bg-[linear-gradient(135deg,rgba(31,122,140,0.38),rgba(46,196,182,0.10))] shadow-[inset_0_1px_0_rgba(255,255,255,0.08)]"
                    transition={reduceMotion ? { duration: 0 } : { type: "spring", stiffness: 420, damping: 34, mass: 0.7 }}
                    aria-hidden="true"
                  />
                ) : null}
                <span className="relative z-10 flex min-w-0 flex-1 items-center gap-3">
                  <span className={cn(
                    "flex size-7 items-center justify-center rounded-md border transition-colors duration-150",
                    active ? "border-[#4aa9ba]/50 bg-[#1b5f73]/40 text-[#7fe3d6]" : "border-transparent bg-white/[0.03] text-[#89aeca] group-hover:bg-white/[0.06] group-hover:text-[#cfe6f3]",
                  )}>
                    <Icon className="size-4 shrink-0" aria-hidden="true" />
                  </span>
                  <span className="min-w-0 flex-1">{item.label}</span>
                  <span className={cn("h-4 w-1 rounded-full transition-all duration-200", active ? "bg-[#2ec4b6] opacity-100" : "bg-transparent opacity-0")} aria-hidden="true" />
                </span>
              </button>
            );
          })}
        </nav>

        <div className="mt-5 rounded-xl border border-[#2a4e6e] bg-[#0c2238]/60 p-3">
          <p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-[#7fa6c2]">Workspace context</p>
          <dl className="mt-2 space-y-1.5 text-[11px]">
            <div className="flex items-center justify-between gap-3">
              <dt className="text-[#89aeca]">Region</dt>
              <dd className="font-medium text-[#e7f1f8]">{contextRegion ?? "Delhi-NCR"}</dd>
            </div>
            <div className="flex items-center justify-between gap-3">
              <dt className="text-[#89aeca]">Pollutant</dt>
              <dd className="font-medium text-[#e7f1f8]">{contextPollutant ?? "PM2.5"}</dd>
            </div>
            <div className="flex items-center justify-between gap-3">
              <dt className="text-[#89aeca]">Mode</dt>
              <dd className="inline-flex items-center gap-1.5 font-medium text-[#e7f1f8]">
                {mode === "demo" ? <FlaskConical className="size-3 text-[#7fe3d6]" aria-hidden="true" /> : <Radio className="size-3 text-[#7fe3d6]" aria-hidden="true" />}
                {modeLabel}
              </dd>
            </div>
          </dl>
        </div>
      </div>

      {/* Bottom status (persistent) */}
      <div className="shrink-0 border-t border-[#234762] px-4 py-4">
        <div className="flex items-center gap-2 text-[11px] text-[#9fc2d8]">
          <span className={cn(
            "size-2 rounded-full",
            mode === "demo" ? "bg-[#7fe3d6]" : liveStatus === "connected" ? "bg-[#7fbf3f]" : liveStatus === "error" ? "bg-[#f28b6b]" : liveStatus === "partial" ? "bg-[#f2c36b]" : "bg-[#89aeca]"
          )} aria-hidden="true" />
          <span className="font-medium text-[#d7e8f4]">{mode === "demo" ? "Demo workspace" : "Live workspace"}</span>
        </div>
        <p className="mt-2 text-[10px] leading-4 text-[#7fa6c2]">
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
    <div className="sticky top-0 z-40 border-b border-[#234762] bg-[#102f4d]/96 backdrop-blur lg:hidden">
      <div className="flex items-center justify-between gap-3 px-4 py-3">
        <div className="flex items-center gap-2.5">
          <div className="flex size-8 items-center justify-center rounded-lg bg-[linear-gradient(135deg,#1f7a8c_0%,#2ec4b6_100%)] text-white">
            <Wind className="size-4" aria-hidden="true" />
          </div>
          <div>
            <p className="text-[14px] font-semibold text-white">AeroTrace</p>
            <p className="text-[10px] text-[#9fc2d8]">Atmospheric investigation</p>
          </div>
        </div>
        <ModeToggle
          mode={mode}
          onModeChange={onModeChange}
          onRefresh={onRefresh}
          refreshing={refreshing}
          apiOrigin={apiOrigin}
          liveStatus={liveStatus}
          tone="dark"
        />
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
                "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#7fd7e3]",
                active ? "text-white" : "text-[#bfd3e3] hover:bg-white/[0.06] hover:text-white",
              )}
            >
              {active ? (
                <motion.span
                  layoutId={reduceMotion ? undefined : "mobile-nav-active"}
                  className="absolute inset-0 rounded-md border border-[#3a8fa0]/60 bg-[linear-gradient(135deg,rgba(31,122,140,0.35),rgba(46,196,182,0.12))]"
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
