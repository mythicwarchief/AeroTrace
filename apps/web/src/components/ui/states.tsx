import type { ReactNode } from "react";
import { AlertCircle, Inbox } from "lucide-react";

import { cn } from "@/lib/utils";

interface StateProps {
  title: string;
  description?: string;
  className?: string;
  action?: ReactNode;
}

export function EmptyState({ title, description, className, action }: StateProps) {
  return (
    <div
      className={cn(
        "rounded-lg border border-dashed border-border bg-surface-muted/40 px-5 py-8 text-center",
        className,
      )}
      role="status"
    >
      <div className="mx-auto mb-3 flex size-10 items-center justify-center rounded-full border border-border bg-panel text-foreground-muted">
        <Inbox className="size-4" aria-hidden="true" />
      </div>
      <p className="text-[14px] font-medium text-foreground">{title}</p>
      {description ? <p className="mx-auto mt-1.5 max-w-md text-[12px] leading-6 text-foreground-muted">{description}</p> : null}
      {action ? <div className="mt-4 flex justify-center">{action}</div> : null}
    </div>
  );
}

export function ErrorState({ title, description, className, action }: StateProps) {
  return (
    <div
      className={cn(
        "rounded-lg border border-suspect-border bg-suspect-muted/40 px-5 py-6",
        className,
      )}
      role="alert"
    >
      <div className="flex items-start gap-3">
        <div className="mt-0.5 flex size-8 shrink-0 items-center justify-center rounded-full bg-panel text-suspect">
          <AlertCircle className="size-4" aria-hidden="true" />
        </div>
        <div className="min-w-0">
          <p className="text-[14px] font-medium text-foreground">{title}</p>
          {description ? <p className="mt-1 text-[12px] leading-6 text-foreground-muted">{description}</p> : null}
          {action ? <div className="mt-3">{action}</div> : null}
        </div>
      </div>
    </div>
  );
}
