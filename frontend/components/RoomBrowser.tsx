"use client";

import { useCallback, useEffect, useState } from "react";
import { Star, ArrowUpDown, VolumeX, BedDouble } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useToast } from "@/lib/toast";
import { useI18n } from "@/lib/i18n";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState } from "@/components/ui/empty-state";
import { Label } from "@/components/ui/input";
import type { Receipt } from "@/components/ReceiptModal";
import { cn } from "@/lib/utils";

type FreeRoom = {
  room_no: number;
  room_type: string;
  floor: number;
  near_elevator: boolean;
  quiet_zone: boolean;
  last_cleaned_at: string | null;
  recommended: boolean;
};

type Tri = "any" | "yes" | "no";

export default function RoomBrowser({
  open,
  onOpenChange,
  guestName,
  onChecked,
}: {
  open: boolean;
  onOpenChange: (o: boolean) => void;
  guestName: string;
  onChecked: (receipt: Receipt) => void;
}) {
  const { token } = useAuth();
  const { notify } = useToast();
  const { t } = useI18n();
  const [floor, setFloor] = useState("any");
  const [elevator, setElevator] = useState<Tri>("any");
  const [quiet, setQuiet] = useState<Tri>("any");
  const [rooms, setRooms] = useState<FreeRoom[] | null>(null);
  const [picking, setPicking] = useState<number | null>(null);

  const triParam = (v: Tri) => (v === "any" ? null : v === "yes" ? "true" : "false");

  const load = useCallback(async () => {
    setRooms(null);
    const qs = new URLSearchParams();
    if (floor !== "any") qs.set("floor", floor);
    const ne = triParam(elevator);
    if (ne) qs.set("near_elevator", ne);
    const q = triParam(quiet);
    if (q) qs.set("quiet", q);
    const res = await api(`/reception/rooms/free?${qs.toString()}`, { token });
    if (res.ok) setRooms(res.data.rooms);
    else {
      setRooms([]);
      notify(res.data?.error || `Error ${res.status}`, "err");
    }
  }, [floor, elevator, quiet, token, notify]);

  useEffect(() => {
    if (open) load();
  }, [open, load]);

  async function pick(roomNo: number) {
    if (!guestName.trim()) return notify(t("need_name_first"), "err");
    setPicking(roomNo);
    const res = await api("/reception/checkin", {
      method: "POST",
      token,
      body: { room_no: roomNo, guest_name: guestName.trim() },
    });
    setPicking(null);
    if (res.ok) {
      notify(`${t("act_checkin")} → ${res.data.room_no}`, "ok");
      onOpenChange(false);
      if (res.data.receipt) onChecked(res.data.receipt as Receipt);
    } else {
      notify(res.data?.error || `Error ${res.status}`, "err");
      load();
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-2xl">
        <DialogHeader>
          <DialogTitle>{t("free_rooms")}</DialogTitle>
        </DialogHeader>

        <div className="grid grid-cols-3 gap-3">
          <div>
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
          <div>
            <Label>{t("filter_elevator")}</Label>
            <Select value={elevator} onValueChange={(v) => setElevator(v as Tri)}>
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="any">{t("any")}</SelectItem>
                <SelectItem value="yes">{t("yes")}</SelectItem>
                <SelectItem value="no">{t("no")}</SelectItem>
              </SelectContent>
            </Select>
          </div>
          <div>
            <Label>{t("filter_quiet")}</Label>
            <Select value={quiet} onValueChange={(v) => setQuiet(v as Tri)}>
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="any">{t("any")}</SelectItem>
                <SelectItem value="yes">{t("yes")}</SelectItem>
                <SelectItem value="no">{t("no")}</SelectItem>
              </SelectContent>
            </Select>
          </div>
        </div>

        <div className="max-h-[55vh] overflow-y-auto pr-1">
          {!rooms ? (
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
              {Array.from({ length: 6 }).map((_, i) => (
                <Skeleton key={i} className="h-[120px] w-full" />
              ))}
            </div>
          ) : rooms.length === 0 ? (
            <EmptyState icon={BedDouble} title={t("no_free_rooms")} />
          ) : (
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
              {rooms.map((r) => (
                <Card
                  key={r.room_no}
                  className={cn(
                    "p-3",
                    r.recommended && "ring-1 ring-[hsl(var(--champagne))]"
                  )}
                >
                  <div className="flex items-center justify-between">
                    <span className="text-lg font-bold">{r.room_no}</span>
                    {r.recommended && (
                      <Badge variant="primary" className="gap-1">
                        <Star className="h-3 w-3 fill-current" />
                        {t("recommended")}
                      </Badge>
                    )}
                  </div>
                  <div className="mt-0.5 text-xs capitalize text-muted-foreground">
                    {r.room_type} · {r.floor}F
                  </div>
                  <div className="mt-2 flex flex-wrap gap-1">
                    {r.near_elevator && (
                      <Badge variant="info" className="gap-1">
                        <ArrowUpDown className="h-3 w-3" />
                        {t("near_elevator_short")}
                      </Badge>
                    )}
                    {r.quiet_zone && (
                      <Badge variant="success" className="gap-1">
                        <VolumeX className="h-3 w-3" />
                        {t("filter_quiet")}
                      </Badge>
                    )}
                  </div>
                  <Button
                    size="sm"
                    variant={r.recommended ? "default" : "secondary"}
                    className="mt-3 w-full"
                    disabled={picking !== null}
                    onClick={() => pick(r.room_no)}
                  >
                    {picking === r.room_no ? "…" : t("pick_here")}
                  </Button>
                </Card>
              ))}
            </div>
          )}
        </div>
      </DialogContent>
    </Dialog>
  );
}
