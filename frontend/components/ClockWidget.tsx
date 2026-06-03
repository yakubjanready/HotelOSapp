"use client";

import { useCallback, useEffect, useState } from "react";
import { Clock, LogIn, LogOut } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useToast } from "@/lib/toast";
import { useI18n } from "@/lib/i18n";
import { Button } from "@/components/ui/button";

type Shift = { clock_in: string; open: boolean } | null;

export default function ClockWidget() {
  const { token } = useAuth();
  const { notify } = useToast();
  const { t } = useI18n();
  const [shift, setShift] = useState<Shift>(null);
  const [loaded, setLoaded] = useState(false);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    const res = await api("/shifts/me", { token });
    if (res.ok) setShift(res.data.shift);
    setLoaded(true);
  }, [token]);

  useEffect(() => {
    load();
  }, [load]);

  async function toggle() {
    setBusy(true);
    if (shift?.open) {
      const reason = window.prompt(t("clock_reason")) ?? "";
      const res = await api("/shifts/clock-out", { method: "POST", token, body: { reason } });
      if (res.ok) {
        notify(t("clock_out"), "ok");
        setShift(null);
      } else notify(res.data?.error || `Error ${res.status}`, "err");
    } else {
      const res = await api("/shifts/clock-in", { method: "POST", token, body: {} });
      if (res.ok) {
        notify(t("clock_in"), "ok");
        setShift(res.data.shift);
      } else notify(res.data?.error || `Error ${res.status}`, "err");
    }
    setBusy(false);
  }

  if (!loaded) return null;

  return (
    <Button variant={shift?.open ? "outline" : "secondary"} size="sm" disabled={busy} onClick={toggle}>
      {shift?.open ? <LogOut /> : <LogIn />}
      {shift?.open ? (
        <span className="hidden items-center gap-1 sm:inline-flex">
          <Clock className="h-3.5 w-3.5 text-emerald-500" />
          {new Date(shift.clock_in).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
        </span>
      ) : (
        <span className="hidden md:inline">{t("clock_in")}</span>
      )}
    </Button>
  );
}
