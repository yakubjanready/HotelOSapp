"use client";

import { useEffect, useState } from "react";
import { UtensilsCrossed } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useToast } from "@/lib/toast";
import { useI18n } from "@/lib/i18n";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input, Label } from "@/components/ui/input";
import { cn } from "@/lib/utils";

type MenuItem = { id: number; code: string; name: string; price: number };

export default function OrderForm() {
  const { token } = useAuth();
  const { notify } = useToast();
  const { t } = useI18n();
  const [room, setRoom] = useState("");
  const [items, setItems] = useState<string[]>([]);
  const [menu, setMenu] = useState<MenuItem[]>([]);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api("/roomservice/menu?available=true", { token }).then((r) => {
      if (r.ok) setMenu(r.data.menu);
    });
  }, [token]);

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
          {menu.map((item) => (
            <button
              type="button"
              key={item.code}
              onClick={() => toggle(item.code)}
              className={cn(
                "rounded-full border px-2.5 py-1 text-xs capitalize transition-colors",
                items.includes(item.code)
                  ? "border-primary bg-primary font-semibold text-primary-foreground"
                  : "border-border text-muted-foreground hover:text-foreground"
              )}
            >
              {item.name}
            </button>
          ))}
        </div>
      </form>
    </Card>
  );
}
