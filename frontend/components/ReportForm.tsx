"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useToast } from "@/lib/toast";
import { useI18n } from "@/lib/i18n";

const URGENCIES = ["critical", "high", "normal", "low"];

export default function ReportForm() {
  const { token } = useAuth();
  const { notify } = useToast();
  const { t } = useI18n();
  const [room, setRoom] = useState("");
  const [urgency, setUrgency] = useState("normal");
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    const res = await api("/maintenance/report", {
      method: "POST",
      token,
      body: { room_no: Number(room), urgency },
    });
    setBusy(false);
    if (res.ok) {
      notify(`${t("act_report")} → #${room}`, "ok");
      setRoom("");
    } else {
      notify(res.data?.error || `Error ${res.status}`, "err");
    }
  }

  return (
    <form onSubmit={submit} className="card p-3 flex items-end gap-3 mb-3">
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
      <div>
        <label className="block text-[11px] text-muted mb-1">{t("lbl_urgency")}</label>
        <select
          value={urgency}
          onChange={(e) => setUrgency(e.target.value)}
          className="rounded-lg bg-onyx border border-white/10 px-2.5 py-2 text-sm capitalize"
        >
          {URGENCIES.map((u) => (
            <option key={u} value={u}>
              {u}
            </option>
          ))}
        </select>
      </div>
      <button
        disabled={busy}
        className="ml-auto rounded-lg bg-champagne text-onyx text-sm font-semibold px-4 py-2 hover:brightness-110 disabled:opacity-60"
      >
        {t("act_report")}
      </button>
    </form>
  );
}
