"use client";

import { useState } from "react";
import { Wrench } from "lucide-react";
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
    <Card className="mb-3 p-3">
      <form onSubmit={submit} className="flex items-end gap-3">
        <div className="w-24">
          <Label>{t("lbl_room")}</Label>
          <Input
            value={room}
            onChange={(e) => setRoom(e.target.value)}
            required
            inputMode="numeric"
          />
        </div>
        <div className="w-36">
          <Label>{t("lbl_urgency")}</Label>
          <Select value={urgency} onValueChange={setUrgency}>
            <SelectTrigger>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {URGENCIES.map((u) => (
                <SelectItem key={u} value={u}>
                  {u}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <Button type="submit" disabled={busy} className="ml-auto">
          <Wrench />
          {t("act_report")}
        </Button>
      </form>
    </Card>
  );
}
