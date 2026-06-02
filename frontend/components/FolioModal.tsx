"use client";

import { useEffect, useState, useCallback } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useToast } from "@/lib/toast";
import { useI18n } from "@/lib/i18n";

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

export default function FolioModal({ roomNo, onClose }: { roomNo: number; onClose: () => void }) {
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
      <span className="text-muted">{label}</span>
      <span className={accent}>${value.toFixed(2)}</span>
    </div>
  );

  return (
    <div
      className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-6"
      onClick={onClose}
    >
      <div className="card w-full max-w-md p-6" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between mb-4">
          <h3 className="font-display text-xl text-champagne">
            {t("folio")} · {t("lbl_room")} {roomNo}
          </h3>
          <button onClick={onClose} className="text-muted hover:text-ivory text-sm">
            {t("close")}
          </button>
        </div>

        {!folio ? (
          <p className="text-muted text-sm">…</p>
        ) : (
          <div className="text-sm">
            {row(`${t("f_room")} (${folio.nights}n)`, folio.room_charge)}
            {row(t("f_services"), folio.service_total)}
            {folio.discount > 0 && row("Discount", -folio.discount)}
            {row(t("f_tax"), folio.tax)}
            <div className="border-t border-white/10 my-2" />
            {row(t("f_total"), folio.total, "font-semibold")}
            {row(t("f_paid"), folio.paid, "text-emerald-300")}
            {row(t("f_balance"), folio.balance, "font-bold text-champagne")}

            {can("billing:create") && folio.balance > 0 && (
              <button
                onClick={pay}
                disabled={busy}
                className="mt-4 w-full rounded-xl bg-champagne text-onyx font-semibold py-2.5 hover:brightness-110 disabled:opacity-60"
              >
                {t("pay")} · ${folio.balance.toFixed(2)}
              </button>
            )}
            {folio.balance <= 0 && (
              <p className="mt-3 text-center text-emerald-300 text-sm">✓ Settled</p>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
