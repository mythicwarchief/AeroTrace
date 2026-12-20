import type { ReactNode } from "react";

interface AppShellProps {
  nav: ReactNode;
  header: ReactNode;
  children: ReactNode;
  footer?: ReactNode;
}

export function AppShell({ nav, header, children, footer }: AppShellProps) {
  return (
    <div className="min-h-screen bg-background text-foreground lg:h-dvh lg:min-h-[560px] lg:overflow-hidden">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-3 focus:z-[80] focus:rounded-md focus:border focus:border-border-strong focus:bg-panel focus:px-3 focus:py-2 focus:text-sm focus:text-foreground"
      >
        Skip to content
      </a>
      <div className="mx-auto flex min-h-screen w-full max-w-[1680px] flex-col lg:h-full lg:min-h-0 lg:flex-row">
        {nav}
        <div className="flex min-w-0 flex-1 flex-col lg:min-h-0">
          {header}
          <main id="main-content" className="flex-1 px-4 py-6 sm:px-6 lg:min-h-0 lg:overflow-y-auto lg:px-8">
            <div className="mx-auto flex w-full max-w-[1320px] flex-col gap-6">{children}</div>
            {footer ? (
              <footer className="mx-auto mt-8 w-full max-w-[1320px] border-t border-border py-4 text-xs text-foreground-muted">
                {footer}
              </footer>
            ) : null}
          </main>
        </div>
      </div>
    </div>
  );
}
