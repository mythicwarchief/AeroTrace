import type { ReactNode } from "react";

import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { cn } from "@/lib/utils";

export function SectionCard({
  title,
  description,
  action,
  children,
  className,
  contentClassName,
}: {
  title: string;
  description?: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
  contentClassName?: string;
}) {
  return (
    <Card className={cn("overflow-hidden", className)}>
      <CardHeader className="gap-3 px-5 py-4">
        <div className="min-w-0">
          <CardTitle className="text-[14px] font-semibold tracking-[-0.01em] text-foreground">{title}</CardTitle>
          {description ? <CardDescription className="mt-1 text-[12px] leading-5">{description}</CardDescription> : null}
        </div>
        {action ? <div className="shrink-0">{action}</div> : null}
      </CardHeader>
      <CardContent className={cn("px-5 py-4", contentClassName)}>{children}</CardContent>
    </Card>
  );
}

export function StatBlock({
  label,
  value,
  detail,
  tone = "default",
}: {
  label: string;
  value: string;
  detail?: string;
  tone?: "default" | "observation" | "suspect" | "missing";
}) {
  const toneClass =
    tone === "observation"
      ? "text-observation"
      : tone === "suspect"
        ? "text-suspect"
        : tone === "missing"
          ? "text-foreground-subtle"
          : "text-foreground";
  return (
    <div className="min-w-0">
      <p className="text-[11px] font-medium uppercase tracking-[0.12em] text-foreground-subtle">{label}</p>
      <p className={cn("mt-2 text-[22px] font-semibold tracking-[-0.02em]", toneClass)}>{value}</p>
      {detail ? <p className="mt-1 text-[12px] leading-5 text-foreground-muted">{detail}</p> : null}
    </div>
  );
}

export function FieldRow({
  label,
  value,
  mono = false,
}: {
  label: string;
  value: ReactNode;
  mono?: boolean;
}) {
  return (
    <div className="flex items-start justify-between gap-4 border-b border-border py-2.5 last:border-b-0 last:pb-0 first:pt-0">
      <dt className="text-[12px] text-foreground-muted">{label}</dt>
      <dd className={cn("min-w-0 text-right text-[12px] text-foreground", mono && "font-mono text-[11px]")}>{value}</dd>
    </div>
  );
}
