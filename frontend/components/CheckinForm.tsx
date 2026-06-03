"use client";

import { useState } from "react";
import { UserPlus } from "lucide-react";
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
import ReceiptModal, { type Receipt } from "@/components/ReceiptModal";

const TYPES = ["single", "double", "suite", "accessible", "presidential"];

export default function CheckinForm() {
  const { token } = useAuth();
  const { notify } = useToast();
  const { t } = useI18n();
  const [roomType, setRoomType] = useState("single");
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [receipt, setReceipt] = useState<Receipt | null>(null);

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
      if (res.data.receipt) setReceipt(res.data.receipt as Receipt);
    } else {
      notify(res.data?.error || `Error ${res.status}`, "err");
    }
  }

  return (
    <Card className="mb-3 p-3">
      <form onSubmit={submit} className="flex flex-wrap items-end gap-3">
        <div className="w-40">
          <Label>{t("lbl_type")}</Label>
          <Select value={roomType} onValueChange={setRoomType}>
            <SelectTrigger>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {TYPES.map((ty) => (
                <SelectItem key={ty} value={ty}>
                  {ty}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <div className="min-w-[160px] flex-1">
          <Label>{t("lbl_guest")}</Label>
          <Input value={name} onChange={(e) => setName(e.target.value)} required />
        </div>
        <Button type="submit" disabled={busy}>
          <UserPlus />
          {t("act_checkin")}
        </Button>
      </form>
      {receipt && <ReceiptModal receipt={receipt} onClose={() => setReceipt(null)} />}
    </Card>
  );
}
