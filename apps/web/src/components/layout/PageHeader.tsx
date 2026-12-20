import type { ReactNode } from "react";

import { Badge } from "@/components/ui/badge";
import { StatusIndicator } from "@/components/layout/StatusIndicator";
import type { InvestigationWorkflowStatus } from "@/types/investigation";
import { cn } from "@/lib/utils";

interface PageHeaderProps {
  eyebrow?: string;
  title: string;
  description?: string;
  status?: InvestigationWorkflowStatus | null;
  isDemoData: boolean;
  meta?: ReactNode;
  className?: string;
}

export function PageHeader({
  eyebrow,
  title,
  description,
  status,
  isDemoData,
  meta,
  className,
}: PageHeaderProps) {
  return (
    <header className={cn("border-b border-border bg-background/95 backdrop-blur-[2px]", className)}>
      <div className="mx-auto flex w-full max-w-[1320px] flex-col gap-4 px-4 py-5 sm:px-6 lg:px-8">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0">
            {eyebrow ? (
              <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-foreground-subtle">
                {eyebrow}
              </p>
            ) : null}
            <div className="mt-2 flex flex-wrap items-center gap-3">
              <h1 className="font-serif text-[32px] leading-[1.1] tracking-[-0.02em] text-foreground sm:text-[38px]">
                {title}
              </h1>
              {isDemoData ? (
                <Badge variant="demo" className="normal-case tracking-normal">
                  Demo data
                </Badge>
              ) : null}
              {status ? <StatusIndicator status={status} /> : null}
            </div>
            {description ? (
              <p className="mt-3 max-w-3xl text-[14px] leading-7 text-foreground-muted">{description}</p>
            ) : null}
          </div>

          <div className="flex shrink-0 flex-col items-start gap-2 lg:items-end">
            {isDemoData ? (
              <p className="max-w-sm text-[11px] leading-relaxed text-foreground-subtle lg:text-right">
                Static synthetic fixture for layout review. Not real observations or backend findings.
              </p>
            ) : (
              <p className="max-w-sm text-[11px] leading-relaxed text-foreground-subtle lg:text-right">
                Live mode shows only configured API responses. Missing data stays unavailable.
              </p>
            )}
          </div>
        </div>

        {meta ? <div className="flex flex-wrap gap-x-5 gap-y-2 border-t border-border pt-3">{meta}</div> : null}
      </div>
    </header>
  );
}

export function MetaItem({
  label,
  value,
  mono = false,
}: {
  label: string;
  value: string;
  mono?: boolean;
}) {
  return (
    <div className="min-w-0">
      <p className="text-[10px] font-semibold uppercase tracking-[0.12em] text-foreground-subtle">{label}</p>
      <p className={cn("mt-1 text-[12px] text-foreground", mono && "font-mono text-[11px] text-foreground-muted")}>
        {value}
      </p>
    </div>
  );
}
