"use client";

import { useState } from "react";
import { BellRing } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useToast } from "@/lib/toast";
import { useI18n } from "@/lib/i18n";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input, Label } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";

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
    <Card className="mb-3 space-y-3 p-3">
      <form onSubmit={submit} className="space-y-3">
        <div className="flex items-end gap-2">
          <div className="w-20">
            <Label>{t("lbl_room")}</Label>
            <Input
              value={room}
              onChange={(e) => setRoom(e.target.value)}
              required
              inputMode="numeric"
            />
          </div>
          <div className="w-40">
            <Label>{t("lbl_kind")}</Label>
            <Select value={kind} onValueChange={setKind}>
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {KINDS.map((k) => (
                  <SelectItem key={k} value={k}>
                    {k}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <Button type="submit" disabled={busy} className="ml-auto">
            <BellRing />
            {t("act_order")}
          </Button>
        </div>
        <Input
          value={details}
          onChange={(e) => setDetails(e.target.value)}
          placeholder={t("lbl_details")}
        />
      </form>
    </Card>
  );
}
