"use client";

import { useCallback, useEffect, useState } from "react";
import { UtensilsCrossed, Plus, Pencil, Trash2, Check, X } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useToast } from "@/lib/toast";
import { useI18n } from "@/lib/i18n";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input, Label } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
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

type MenuItem = {
  id: number;
  code: string;
  name: string;
  category: string;
  price: number;
  available: boolean;
  image_url: string | null;
};

type Draft = {
  id?: number;
  name: string;
  category: string;
  price: string;
  available: boolean;
  image_url: string;
};

const CATEGORIES = ["breakfast", "starter", "main", "drink", "dessert"];
const EMPTY: Draft = { name: "", category: "main", price: "", available: true, image_url: "" };

export default function MenuManager() {
  const { token } = useAuth();
  const { notify } = useToast();
  const { t } = useI18n();
  const [items, setItems] = useState<MenuItem[] | null>(null);
  const [open, setOpen] = useState(false);
  const [mode, setMode] = useState<"create" | "edit">("create");
  const [draft, setDraft] = useState<Draft>(EMPTY);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    const res = await api("/roomservice/menu", { token });
    if (res.ok) setItems(res.data.menu);
    else notify(res.data?.error || `Error ${res.status}`, "err");
  }, [token, notify]);

  useEffect(() => {
    load();
  }, [load]);

  function openCreate() {
    setMode("create");
    setDraft(EMPTY);
    setOpen(true);
  }

  function openEdit(it: MenuItem) {
    setMode("edit");
    setDraft({
      id: it.id,
      name: it.name,
      category: it.category,
      price: String(it.price),
      available: it.available,
      image_url: it.image_url ?? "",
    });
    setOpen(true);
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    const body = {
      name: draft.name,
      category: draft.category,
      price: Number(draft.price),
      available: draft.available,
      image_url: draft.image_url || null,
    };
    const res =
      mode === "create"
        ? await api("/roomservice/menu", { method: "POST", token, body })
        : await api(`/roomservice/menu/${draft.id}`, { method: "PATCH", token, body });
    setBusy(false);
    if (res.ok) {
      setOpen(false);
      load();
    } else notify(res.data?.error || `Error ${res.status}`, "err");
  }

  async function toggle(it: MenuItem) {
    const res = await api(`/roomservice/menu/${it.id}`, {
      method: "PATCH",
      token,
      body: { available: !it.available },
    });
    if (res.ok) load();
    else notify(res.data?.error || `Error ${res.status}`, "err");
  }

  async function remove(it: MenuItem) {
    const res = await api(`/roomservice/menu/${it.id}`, { method: "DELETE", token });
    if (res.ok) load();
    else notify(res.data?.error || `Error ${res.status}`, "err");
  }

  return (
    <Card className="overflow-hidden p-0">
      <div className="flex items-center justify-between gap-3 border-b border-border p-4">
        <div className="flex items-center gap-2 text-sm font-medium">
          <UtensilsCrossed className="h-4 w-4 text-[hsl(var(--champagne))]" />
          {t("manage_menu")}
        </div>
        <Button size="sm" onClick={openCreate}>
          <Plus />
          {t("add_item")}
        </Button>
      </div>

      {!items ? (
        <div className="space-y-2 p-4">
          {Array.from({ length: 5 }).map((_, i) => (
            <Skeleton key={i} className="h-10 w-full" />
          ))}
        </div>
      ) : items.length === 0 ? (
        <p className="p-6 text-center text-sm text-muted-foreground">{t("no_menu")}</p>
      ) : (
        <div className="divide-y divide-border">
          {items.map((it) => (
            <div key={it.id} className="flex items-center gap-3 px-4 py-2.5 text-sm">
              <div className="flex-1">
                <div className="font-medium">{it.name}</div>
                <div className="text-xs text-muted-foreground">
                  <span className="capitalize">{it.category}</span> · ${it.price.toFixed(2)}
                </div>
              </div>
              <Badge variant={it.available ? "success" : "neutral"}>
                {it.available ? t("menu_available") : t("unavailable")}
              </Badge>
              <Button
                variant="outline"
                size="icon-sm"
                title={t("menu_available")}
                onClick={() => toggle(it)}
              >
                {it.available ? <X /> : <Check />}
              </Button>
              <Button variant="outline" size="icon-sm" onClick={() => openEdit(it)}>
                <Pencil />
              </Button>
              <Button variant="destructive" size="icon-sm" onClick={() => remove(it)}>
                <Trash2 />
              </Button>
            </div>
          ))}
        </div>
      )}

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{mode === "create" ? t("add_item") : t("edit_item")}</DialogTitle>
          </DialogHeader>
          <form onSubmit={submit} className="space-y-4">
            <div>
              <Label>{t("item_name")}</Label>
              <Input
                value={draft.name}
                onChange={(e) => setDraft({ ...draft, name: e.target.value })}
                required
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <Label>{t("menu_category")}</Label>
                <Select
                  value={draft.category}
                  onValueChange={(v) => setDraft({ ...draft, category: v })}
                >
                  <SelectTrigger>
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {CATEGORIES.map((c) => (
                      <SelectItem key={c} value={c}>
                        {c}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div>
                <Label>{t("menu_price")}</Label>
                <Input
                  type="number"
                  min="0"
                  step="0.01"
                  value={draft.price}
                  onChange={(e) => setDraft({ ...draft, price: e.target.value })}
                  required
                />
              </div>
            </div>
            <div>
              <Label>{t("image_url")}</Label>
              <Input
                value={draft.image_url}
                onChange={(e) => setDraft({ ...draft, image_url: e.target.value })}
                placeholder="https://… or /media/{id}"
              />
            </div>
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={draft.available}
                onChange={(e) => setDraft({ ...draft, available: e.target.checked })}
                className="h-4 w-4 accent-[hsl(var(--champagne))]"
              />
              {t("menu_available")}
            </label>
            <Button type="submit" disabled={busy} className="w-full">
              {mode === "create" ? t("add_item") : t("save")}
            </Button>
          </form>
        </DialogContent>
      </Dialog>
    </Card>
  );
}
