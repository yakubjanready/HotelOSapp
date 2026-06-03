import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-medium transition-colors focus:outline-none",
  {
    variants: {
      variant: {
        default: "border-transparent bg-secondary text-secondary-foreground",
        primary:
          "border-transparent bg-primary/15 text-[hsl(var(--primary))]",
        success:
          "border-transparent bg-emerald-500/15 text-emerald-500 dark:text-emerald-300",
        info: "border-transparent bg-blue-500/15 text-blue-500 dark:text-blue-300",
        warning:
          "border-transparent bg-amber-500/15 text-amber-600 dark:text-amber-300",
        danger:
          "border-transparent bg-rose-500/15 text-rose-500 dark:text-rose-300",
        neutral:
          "border-transparent bg-zinc-500/15 text-zinc-500 dark:text-zinc-300",
        outline: "text-foreground",
      },
    },
    defaultVariants: { variant: "default" },
  }
);

export interface BadgeProps
  extends React.HTMLAttributes<HTMLSpanElement>,
    VariantProps<typeof badgeVariants> {}

function Badge({ className, variant, ...props }: BadgeProps) {
  return (
    <span className={cn(badgeVariants({ variant }), className)} {...props} />
  );
}

export { Badge, badgeVariants };
