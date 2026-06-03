"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useToast } from "@/lib/toast";
import { useI18n } from "@/lib/i18n";

const KINDS = ["spa", "restaurant", "transport", "wakeup", "other"];

export default function ConciergeForm() {
  const { token } = useAuth();
  const { notify } = useToast();
  const { t } = useI18n();
  const [room, setRoom] = useState("");
  const [kind, setKind] = useState("spa");
  const [details, setDetails] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    const res = await api("/concierge/request", {
      method: "POST",
      token,
      body: { room_no: Number(room), kind, details },
    });
    setBusy(false);
    if (res.ok) {
      notify(`${t("concierge")} → #${room}`, "ok");
      setDetails("");
    } else {
      notify(res.data?.error || `Error ${res.status}`, "err");
    }
  }

  return (
    <form onSubmit={submit} className="card p-3 mb-3 space-y-2">
      <div className="flex items-end gap-2">
        <div className="w-20">
          <label className="block text-[11px] text-muted mb-1">{t("lbl_room")}</label>
          <input
            value={room}
            onChange={(e) => setRoom(e.target.value)}
            required
            inputMode="numeric"
            className="w-full rounded-lg bg-onyx border border-white/10 px-2.5 py-2 text-sm"
          />
        </div>
        <div>
          <label className="block text-[11px] text-muted mb-1">{t("lbl_kind")}</label>
          <select
            value={kind}
            onChange={(e) => setKind(e.target.value)}
            className="rounded-lg bg-onyx border border-white/10 px-2.5 py-2 text-sm capitalize"
          >
            {KINDS.map((k) => (
              <option key={k} value={k}>
                {k}
              </option>
            ))}
          </select>
        </div>
        <button
          disabled={busy}
          className="ml-auto rounded-lg bg-champagne text-onyx text-sm font-semibold px-4 py-2 hover:brightness-110 disabled:opacity-60"
        >
          {t("act_order")}
        </button>
      </div>
      <input
        value={details}
        onChange={(e) => setDetails(e.target.value)}
        placeholder={t("lbl_details")}
        className="w-full rounded-lg bg-onyx border border-white/10 px-2.5 py-2 text-sm"
      />
    </form>
  );
}
