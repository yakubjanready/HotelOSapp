"use client";

import { useState } from "react";
import { UtensilsCrossed } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useToast } from "@/lib/toast";
import { useI18n } from "@/lib/i18n";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input, Label } from "@/components/ui/input";
import { cn } from "@/lib/utils";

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
    <Card className="mb-3 space-y-3 p-3">
      <form onSubmit={submit} className="space-y-3">
        <div className="flex items-end gap-3">
          <div className="w-24">
            <Label>{t("lbl_room")}</Label>
            <Input
              value={room}
              onChange={(e) => setRoom(e.target.value)}
              required
              inputMode="numeric"
            />
          </div>
          <Button type="submit" disabled={busy} className="ml-auto">
            <UtensilsCrossed />
            {t("act_order")}
          </Button>
        </div>
        <div className="flex flex-wrap gap-2">
          {MENU.map((code) => (
            <button
              type="button"
              key={code}
              onClick={() => toggle(code)}
              className={cn(
                "rounded-full border px-2.5 py-1 text-xs capitalize transition-colors",
                items.includes(code)
                  ? "border-primary bg-primary font-semibold text-primary-foreground"
                  : "border-border text-muted-foreground hover:text-foreground"
              )}
            >
              {code.replace(/_/g, " ")}
            </button>
          ))}
        </div>
      </form>
    </Card>
  );
}
