"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useToast } from "@/lib/toast";
import { useI18n } from "@/lib/i18n";

const MENU = [
  "espresso",
  "cappuccino",
  "club_sandwich",
  "caesar_salad",
  "margherita_pizza",
  "tiramisu",
];

export default function OrderForm() {
  const { token } = useAuth();
  const { notify } = useToast();
  const { t } = useI18n();
  const [room, setRoom] = useState("");
  const [items, setItems] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);

  function toggle(code: string) {
    setItems((cur) => (cur.includes(code) ? cur.filter((c) => c !== code) : [...cur, code]));
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!items.length) return notify("Select at least one item", "err");
    setBusy(true);
    const res = await api("/roomservice/order", {
      method: "POST",
      token,
      body: { room_no: Number(room), items },
    });
    setBusy(false);
    if (res.ok) {
      notify(`${t("act_order")} → #${room}`, "ok");
      setItems([]);
    } else {
      notify(res.data?.error || `Error ${res.status}`, "err");
    }
  }

  return (
    <form onSubmit={submit} className="card p-3 mb-3 space-y-2">
      <div className="flex items-end gap-3">
        <div className="w-24">
          <label className="block text-[11px] text-muted mb-1">{t("lbl_room")}</label>
          <input
            value={room}
            onChange={(e) => setRoom(e.target.value)}
            required
            inputMode="numeric"
            className="w-full rounded-lg bg-onyx border border-white/10 px-2.5 py-2 text-sm"
          />
        </div>
        <button
          disabled={busy}
          className="ml-auto rounded-lg bg-champagne text-onyx text-sm font-semibold px-4 py-2 hover:brightness-110 disabled:opacity-60"
        >
          {t("act_order")}
        </button>
      </div>
      <div className="flex flex-wrap gap-2">
        {MENU.map((code) => (
          <button
            type="button"
            key={code}
            onClick={() => toggle(code)}
            className={`text-xs px-2.5 py-1 rounded-full border ${
              items.includes(code)
                ? "bg-champagne text-onyx border-champagne font-semibold"
                : "border-white/15 text-muted hover:text-ivory"
            }`}
          >
            {code.replace(/_/g, " ")}
          </button>
        ))}
      </div>
    </form>
  );
}
