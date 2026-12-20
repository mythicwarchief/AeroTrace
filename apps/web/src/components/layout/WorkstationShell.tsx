import { useState } from "react"
import type { ReactNode } from "react"
import { PanelLeftClose, PanelLeftOpen, PanelRightClose, PanelRightOpen } from "lucide-react"

type WorkstationLayout = "investigation" | "metadata"

interface WorkstationShellProps {
  topNav: ReactNode
  rail: ReactNode
  canvas: ReactNode
  inspector: ReactNode
  timeSeries: ReactNode
  /** Demo-only full-width analytical layer such as the evidence relationship matrix. */
  evidenceMatrix?: ReactNode
  footer?: ReactNode
  /** Demo uses the three-zone investigation grid; Live uses a wider metadata layout. */
  layout?: WorkstationLayout
}

function ZoneToggle({
  label,
  open,
  onClick,
  controls,
  openIcon: OpenIcon,
  closeIcon: CloseIcon,
}: {
  label: string
  open: boolean
  onClick: () => void
  controls: string
  openIcon: typeof PanelLeftOpen
  closeIcon: typeof PanelLeftClose
}) {
  const Icon = open ? CloseIcon : OpenIcon
  return (
    <button
      type="button"
      onClick={onClick}
      aria-expanded={open}
      aria-controls={controls}
      className="press-feedback inline-flex min-h-8 items-center gap-1.5 rounded border border-border bg-panel-subtle px-2 text-[11px] font-medium text-foreground-muted transition-colors duration-[180ms] ease-out hover:text-foreground"
    >
      <Icon className="size-3.5" aria-hidden="true" />
      {label}
    </button>
  )
}

/** Three-zone forensic workstation with independently collapsible side panels. */
export function WorkstationShell({
  topNav,
  rail,
  canvas,
  inspector,
  timeSeries,
  evidenceMatrix,
  footer,
  layout = "investigation",
}: WorkstationShellProps) {
  const [railOpen, setRailOpen] = useState(true)
  const [inspectorOpen, setInspectorOpen] = useState(true)
  const isMetadataLayout = layout === "metadata"

  return (
    <div className="min-h-screen bg-background text-foreground">
      <a
        href="#workstation-canvas"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[60] focus:rounded border focus:border-border-strong focus:bg-panel focus:px-3 focus:py-2 focus:text-sm focus:text-foreground"
      >
        Skip to investigation canvas
      </a>
      {topNav}

      <main className="mx-auto flex w-full max-w-[1920px] min-w-0 flex-col gap-3 px-3 py-3 sm:px-4 lg:px-5 lg:py-4">
        <div className="flex min-w-0 flex-wrap items-center justify-between gap-2">
          <div className="flex min-w-0 items-center gap-2">
            <span className="text-[10px] font-semibold uppercase tracking-[0.12em] text-foreground-subtle">
              Workstation zones
            </span>
            <span className="font-mono text-[10px] text-foreground-subtle">/ controls · canvas · inspector</span>
          </div>
          <div className="flex items-center gap-1.5">
            <ZoneToggle
              label="Controls"
              open={railOpen}
              onClick={() => setRailOpen((value) => !value)}
              controls="workstation-rail"
              openIcon={PanelLeftOpen}
              closeIcon={PanelLeftClose}
            />
            <ZoneToggle
              label="Inspector"
              open={inspectorOpen}
              onClick={() => setInspectorOpen((value) => !value)}
              controls="workstation-inspector"
              openIcon={PanelRightOpen}
              closeIcon={PanelRightClose}
            />
          </div>
        </div>

        {isMetadataLayout ? (
          <div
            className={
              railOpen
                ? "grid min-w-0 grid-cols-1 gap-3 xl:grid-cols-[minmax(0,248px)_minmax(0,1fr)]"
                : "grid min-w-0 grid-cols-1 gap-3"
            }
          >
            {railOpen ? (
              <aside id="workstation-rail" aria-label="Investigation controls" className="min-w-0">
                {rail}
              </aside>
            ) : null}

            <div className="flex min-w-0 flex-col gap-3">
              <section
                id="workstation-canvas"
                tabIndex={-1}
                aria-label="Investigation canvas"
                className="min-w-0"
              >
                {canvas}
              </section>
              {inspectorOpen ? (
                <aside id="workstation-inspector" aria-label="Forensic inspector" className="min-w-0">
                  {inspector}
                </aside>
              ) : null}
            </div>
          </div>
        ) : (
          <div
            className={
              railOpen
                ? "grid min-w-0 grid-cols-1 gap-3 lg:grid-cols-[minmax(0,248px)_minmax(0,1fr)] xl:grid-cols-[minmax(0,264px)_minmax(0,1fr)_minmax(0,376px)] 2xl:grid-cols-[minmax(0,288px)_minmax(0,1fr)_minmax(0,400px)]"
                : "grid min-w-0 grid-cols-1 gap-3 xl:grid-cols-[minmax(0,1fr)_minmax(0,376px)] 2xl:grid-cols-[minmax(0,1fr)_minmax(0,400px)]"
            }
          >
            {railOpen ? (
              <aside id="workstation-rail" aria-label="Investigation controls" className="min-w-0">
                {rail}
              </aside>
            ) : null}

            <section
              id="workstation-canvas"
              tabIndex={-1}
              aria-label="Investigation canvas"
              className="min-w-0"
            >
              {canvas}
            </section>

            {inspectorOpen ? (
              <aside
                id="workstation-inspector"
                aria-label="Forensic inspector"
                className={railOpen ? "min-w-0 lg:col-span-2 xl:col-span-1" : "min-w-0"}
              >
                {inspector}
              </aside>
            ) : null}
          </div>
        )}

        {evidenceMatrix ? (
          <section aria-label="Evidence relationship matrix" className="min-w-0">
            {evidenceMatrix}
          </section>
        ) : null}

        {timeSeries}
        {footer}
      </main>
    </div>
  )
}
