"use client";

import { Hotel, Printer, X, Wifi, KeyRound, AlertTriangle } from "lucide-react";
import { useI18n } from "@/lib/i18n";
import { Button } from "@/components/ui/button";

export type Receipt = {
  hotel_name: string;
  guest_name: string;
  room_no: number;
  room_type: string;
  floor: number;
  check_in: string;
  check_out: string | null;
  login: string | null;
  password: string | null;
  wifi: { ssid: string; password: string };
};

function fmt(iso: string | null) {
  if (!iso) return "—";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleString();
}

function Row({ label, value, mono }: { label: string; value: string; mono?: boolean }) {
  return (
    <div className="flex items-baseline justify-between gap-4 border-b border-dashed border-black/20 py-1.5">
      <span className="text-xs uppercase tracking-wide text-muted-foreground">{label}</span>
      <span className={mono ? "font-mono text-sm font-semibold" : "text-sm font-medium"}>{value}</span>
    </div>
  );
}

export default function ReceiptModal({ receipt, onClose }: { receipt: Receipt; onClose: () => void }) {
  const { t } = useI18n();

  return (
    <div className="fixed inset-0 z-[80] flex items-center justify-center bg-black/60 p-6">
      <div
        id="receipt-print"
        className="w-full max-w-sm rounded-lg border border-border bg-card p-6 text-card-foreground shadow-soft"
      >
        <div className="mb-4 flex items-center gap-2 border-b border-border pb-3">
          <Hotel className="h-5 w-5 text-[hsl(var(--champagne))]" />
          <div>
            <div className="font-display text-lg font-semibold leading-none">{receipt.hotel_name}</div>
            <div className="mt-1 text-xs text-muted-foreground">{t("receipt_title")}</div>
          </div>
        </div>

        <Row label={t("lbl_guest")} value={receipt.guest_name} />
        <Row label={t("lbl_room")} value={`${receipt.room_no} · ${receipt.room_type} · ${receipt.floor}F`} />
        <Row label={t("rcpt_checkin")} value={fmt(receipt.check_in)} />
        <Row label={t("rcpt_checkout")} value={receipt.check_out ? fmt(receipt.check_out) : t("on_departure")} />

        <div className="my-3 rounded-md border border-[hsl(var(--champagne))]/40 bg-primary/10 p-3">
          <div className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-[hsl(var(--champagne))]">
            <KeyRound className="h-3.5 w-3.5" /> {t("sign_in")}
          </div>
          {receipt.login && receipt.password ? (
            <>
              <Row label={t("rcpt_login")} value={receipt.login} mono />
              <Row label={t("rcpt_password")} value={receipt.password} mono />
            </>
          ) : (
            <div className="flex items-center gap-1.5 text-xs text-rose-500">
              <AlertTriangle className="h-3.5 w-3.5" /> account unavailable
            </div>
          )}
        </div>

        <div className="rounded-md border border-border p-3">
          <div className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
            <Wifi className="h-3.5 w-3.5" /> {t("rcpt_wifi")}
          </div>
          <Row label="SSID" value={receipt.wifi.ssid} mono />
          <Row label={t("rcpt_wifi_pass")} value={receipt.wifi.password} mono />
        </div>

        <p className="mt-3 text-center text-[11px] text-muted-foreground">{t("rcpt_keep_safe")}</p>

        <div className="no-print mt-5 flex gap-2">
          <Button variant="outline" className="flex-1" onClick={onClose}>
            <X />
            {t("close")}
          </Button>
          <Button className="flex-1" onClick={() => window.print()}>
            <Printer />
            {t("print")}
          </Button>
        </div>
      </div>
    </div>
  );
}
