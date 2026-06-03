"use client";

import { useState } from "react";
import { UserPlus, LayoutGrid, VolumeX } from "lucide-react";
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
import RoomBrowser from "@/components/RoomBrowser";
import { cn } from "@/lib/utils";

const TYPES = ["single", "double", "suite", "accessible", "presidential"];

export default function CheckinForm() {
  const { token } = useAuth();
  const { notify } = useToast();
  const { t } = useI18n();
  const [roomType, setRoomType] = useState("single");
  const [name, setName] = useState("");
  const [floor, setFloor] = useState("any");
  const [near, setNear] = useState("any");
  const [quiet, setQuiet] = useState(false);
  const [busy, setBusy] = useState(false);
  const [receipt, setReceipt] = useState<Receipt | null>(null);
  const [browserOpen, setBrowserOpen] = useState(false);

  async function autoCheckin(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    const res = await api("/reception/checkin", {
      method: "POST",
      token,
      body: {
        room_type: roomType,
        guest_name: name,
        floor_pref: floor !== "any" ? Number(floor) : null,
        proximity_pref: near !== "any" ? near : null,
        quiet_pref: quiet || null,
      },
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

  function openBrowser() {
    if (!name.trim()) return notify(t("need_name_first"), "err");
    setBrowserOpen(true);
  }

  return (
    <Card className="mb-3 space-y-3 p-3">
      <form onSubmit={autoCheckin} className="flex flex-wrap items-end gap-3">
        <div className="min-w-[180px] flex-1">
          <Label>{t("lbl_guest")}</Label>
          <Input value={name} onChange={(e) => setName(e.target.value)} required />
        </div>
        <div className="w-36">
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
        <Button type="submit" disabled={busy}>
          <UserPlus />
          {t("auto_checkin")}
        </Button>
      </form>

      {/* Preferences (auto) + manual room picker. */}
      <div className="flex flex-wrap items-end gap-3 border-t border-border pt-3">
        <div className="w-28">
          <Label>{t("filter_floor")}</Label>
          <Select value={floor} onValueChange={setFloor}>
            <SelectTrigger>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="any">{t("any")}</SelectItem>
              <SelectItem value="1">1</SelectItem>
              <SelectItem value="2">2</SelectItem>
              <SelectItem value="3">3</SelectItem>
            </SelectContent>
          </Select>
        </div>
        <div className="w-32">
          <Label>{t("filter_elevator")}</Label>
          <Select value={near} onValueChange={setNear}>
            <SelectTrigger>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="any">{t("any")}</SelectItem>
              <SelectItem value="elevator">{t("filter_elevator")}</SelectItem>
              <SelectItem value="stairs">{t("filter_stairs")}</SelectItem>
            </SelectContent>
          </Select>
        </div>
        <button
          type="button"
          onClick={() => setQuiet((q) => !q)}
          className={cn(
            "inline-flex h-10 items-center gap-1.5 rounded-md border px-3 text-sm transition-colors",
            quiet
              ? "border-primary bg-primary font-medium text-primary-foreground"
              : "border-border text-muted-foreground hover:text-foreground"
          )}
        >
          <VolumeX className="h-4 w-4" />
          {t("prefer_quiet")}
        </button>
        <Button type="button" variant="outline" className="ml-auto" onClick={openBrowser}>
          <LayoutGrid />
          {t("choose_room")}
        </Button>
      </div>

      {receipt && <ReceiptModal receipt={receipt} onClose={() => setReceipt(null)} />}
      <RoomBrowser
        open={browserOpen}
        onOpenChange={setBrowserOpen}
        guestName={name}
        onChecked={(r) => setReceipt(r)}
      />
    </Card>
  );
}
