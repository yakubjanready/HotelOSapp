"use client";

import { useEffect, useState, useCallback } from "react";
import { CheckCircle2, CreditCard } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useToast } from "@/lib/toast";
import { useI18n } from "@/lib/i18n";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";

type Folio = {
  room_no: number;
  nights: number;
  room_charge: number;
  service_total: number;
  charges: { amount: number; description: string }[];
  discount: number;
  tax: number;
  total: number;
  paid: number;
  balance: number;
};

export default function FolioModal({
  roomNo,
  onClose,
}: {
  roomNo: number;
  onClose: () => void;
}) {
  const { token, can } = useAuth();
  const { notify } = useToast();
  const { t } = useI18n();
  const [folio, setFolio] = useState<Folio | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    const res = await api(`/billing/folio/${roomNo}`, { token });
    if (res.ok) setFolio(res.data.folio);
    else notify(res.data?.error || `Error ${res.status}`, "err");
  }, [roomNo, token, notify]);

  useEffect(() => {
    load();
  }, [load]);

  async function pay() {
    setBusy(true);
    const res = await api(`/billing/folio/${roomNo}/pay`, { method: "POST", token, body: {} });
    setBusy(false);
    if (res.ok) {
      notify(`${t("paid_ok")} (${res.data.payment.provider})`, "ok");
      load();
    } else {
      notify(res.data?.error || `Error ${res.status}`, "err");
    }
  }

  const row = (label: string, value: number, accent = "") => (
    <div className="flex justify-between py-1">
      <span className="text-muted-foreground">{label}</span>
      <span className={accent}>${value.toFixed(2)}</span>
    </div>
  );

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>
            {t("folio")} · {t("lbl_room")} {roomNo}
          </DialogTitle>
        </DialogHeader>

        {!folio ? (
          <div className="space-y-2">
            {Array.from({ length: 5 }).map((_, i) => (
              <Skeleton key={i} className="h-5 w-full" />
            ))}
          </div>
        ) : (
          <div className="text-sm">
            {row(`${t("f_room")} (${folio.nights}n)`, folio.room_charge)}
            {row(t("f_services"), folio.service_total)}
            {folio.discount > 0 && row("Discount", -folio.discount)}
            {row(t("f_tax"), folio.tax)}
            <div className="my-2 border-t border-border" />
            {row(t("f_total"), folio.total, "font-semibold")}
            {row(t("f_paid"), folio.paid, "text-emerald-500 dark:text-emerald-300")}
            {row(t("f_balance"), folio.balance, "font-bold text-[hsl(var(--champagne))]")}

            {can("billing:create") && folio.balance > 0 && (
              <Button onClick={pay} disabled={busy} className="mt-4 w-full">
                <CreditCard />
                {t("pay")} · ${folio.balance.toFixed(2)}
              </Button>
            )}
            {folio.balance <= 0 && (
              <p className="mt-3 flex items-center justify-center gap-1.5 text-sm text-emerald-500 dark:text-emerald-300">
                <CheckCircle2 className="h-4 w-4" /> Settled
              </p>
            )}
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}
