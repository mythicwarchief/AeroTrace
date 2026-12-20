import { cva, type VariantProps } from "class-variance-authority";
import type * as React from "react";

import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 text-[10px] font-medium tracking-[0.02em] transition-colors duration-150",
  {
    variants: {
      variant: {
        default: "border-border bg-surface-muted text-foreground-muted",
        queued: "border-missing-border bg-missing-muted text-missing",
        running: "border-model-output-border bg-model-output-muted text-model-output",
        completed: "border-observation-border bg-observation-muted text-observation",
        failed: "border-suspect-border bg-suspect-muted text-suspect",
        supporting: "border-interpretation-border bg-interpretation-muted text-interpretation-foreground",
        contradictory: "border-suspect-border bg-suspect-muted text-suspect-foreground",
        contextual: "border-accent-brand-border bg-accent-brand-muted text-context-foreground",
        missing: "border-missing-border bg-missing-muted text-missing",
        demo: "border-interpretation-border bg-interpretation-muted text-interpretation-foreground",
      },
    },
    defaultVariants: {
      variant: "default",
    },
  },
);

export interface BadgeProps
  extends React.HTMLAttributes<HTMLSpanElement>,
    VariantProps<typeof badgeVariants> {}

function Badge({ className, variant, ...props }: BadgeProps) {
  return <span className={cn(badgeVariants({ variant }), className)} {...props} />;
}

export { Badge };
