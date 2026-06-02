"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useToast } from "@/lib/toast";
import { useI18n } from "@/lib/i18n";

const TYPES = ["single", "double", "suite", "accessible", "presidential"];

export default function CheckinForm() {
  const { token } = useAuth();
  const { notify } = useToast();
  const { t } = useI18n();
  const [roomType, setRoomType] = useState("single");
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    const res = await api("/reception/checkin", {
      method: "POST",
      token,
      body: { room_type: roomType, guest_name: name, floor_pref: null, proximity_pref: null },
    });
    setBusy(false);
    if (res.ok) {
      notify(`${t("act_checkin")} → ${res.data.room_no}`, "ok");
      setName("");
    } else {
      notify(res.data?.error || `Error ${res.status}`, "err");
    }
  }

  return (
    <form onSubmit={submit} className="card p-3 flex flex-wrap items-end gap-3 mb-3">
      <div>
        <label className="block text-[11px] text-muted mb-1">{t("lbl_type")}</label>
        <select
          value={roomType}
          onChange={(e) => setRoomType(e.target.value)}
          className="rounded-lg bg-onyx border border-white/10 px-2.5 py-2 text-sm capitalize"
        >
          {TYPES.map((ty) => (
            <option key={ty} value={ty}>
              {ty}
            </option>
          ))}
        </select>
      </div>
      <div className="flex-1 min-w-[160px]">
        <label className="block text-[11px] text-muted mb-1">{t("lbl_guest")}</label>
        <input
          value={name}
          onChange={(e) => setName(e.target.value)}
          required
          className="w-full rounded-lg bg-onyx border border-white/10 px-2.5 py-2 text-sm"
        />
      </div>
      <button
        disabled={busy}
        className="rounded-lg bg-champagne text-onyx text-sm font-semibold px-4 py-2 hover:brightness-110 disabled:opacity-60"
      >
        {t("act_checkin")}
      </button>
    </form>
  );
}
