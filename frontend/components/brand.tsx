"use client";

import { Hotel } from "lucide-react";
import { useI18n } from "@/lib/i18n";
import { cn } from "@/lib/utils";

export function Brand({
  size = "md",
  className,
}: {
  size?: "md" | "lg";
  className?: string;
}) {
  const { t } = useI18n();
  const lg = size === "lg";
  return (
    <div className={cn("flex items-center gap-3", className)}>
      <span
        className={cn(
          "grid place-items-center rounded-xl bg-primary/15 text-[hsl(var(--champagne))] ring-1 ring-primary/20",
          lg ? "h-12 w-12" : "h-10 w-10"
        )}
      >
        <Hotel className={lg ? "h-6 w-6" : "h-5 w-5"} />
      </span>
      <div>
        <h1
          className={cn(
            "font-display font-semibold leading-none text-[hsl(var(--champagne))]",
            lg ? "text-2xl" : "text-xl"
          )}
        >
          {t("app_title")}
        </h1>
        <p className="mt-1 text-xs text-muted-foreground">{t("subtitle")}</p>
      </div>
    </div>
  );
}
