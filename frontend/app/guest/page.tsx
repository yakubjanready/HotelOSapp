"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  BedDouble,
  LogOut,
  UtensilsCrossed,
  BellRing,
  Receipt as ReceiptIcon,
  Plus,
  Minus,
  Sparkles,
  Wrench,
  Video,
  MessageSquare,
  CreditCard,
} from "lucide-react";
import { useAuth } from "@/lib/auth";
import { useI18n } from "@/lib/i18n";
import { useToast } from "@/lib/toast";
import { api } from "@/lib/api";
import FolioModal from "@/components/FolioModal";
import { Brand } from "@/components/brand";
import { ThemeToggle } from "@/components/theme-toggle";
import LangSwitcher from "@/components/LangSwitcher";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input, Label } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState } from "@/components/ui/empty-state";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { PageTransition } from "@/components/ui/motion";

type Stay = {
  room_no: number;
  room_type: string;
  floor: number;
  status: string;
  guest_name: string;
  check_in: string;
  nightly_rate: number;
  charges: { amount: number; description: string }[];
};

const KINDS = ["spa", "restaurant", "transport", "wakeup", "other"];

type MenuItem = {
  id: number;
  code: string;
  name: string;
  category: string;
  price: number;
  available: boolean;
  image_url: string | null;
};

export default function GuestPortalPage() {
  const { user, token, ready, logout } = useAuth();
  const { t } = useI18n();
  const { notify } = useToast();
  const router = useRouter();
  const [stay, setStay] = useState<Stay | null>(null);
  const [missing, setMissing] = useState(false);
  const [folioOpen, setFolioOpen] = useState(false);

  useEffect(() => {
    if (ready && !user) router.replace("/");
    if (ready && user && user.role !== "guest") router.replace("/dashboard");
  }, [ready, user, router]);

  const load = useCallback(async () => {
    const res = await api("/reception/me", { token });
    if (res.ok) setStay(res.data.stay);
    else setMissing(true);
  }, [token]);

  useEffect(() => {
    if (token) load();
  }, [token, load]);

  async function startCall() {
    const res = await api("/video/call", { method: "POST", token, body: { target_role: "concierge" } });
    if (res.ok) {
      sessionStorage.setItem("hotelos.call", JSON.stringify(res.data));
      router.push("/call");
    } else notify(res.data?.error || `Error ${res.status}`, "err");
  }

  async function quickRequest(kind: string, details: string) {
    if (!stay) return;
    const res = await api("/concierge/request", {
      method: "POST",
      token,
      body: { room_no: stay.room_no, kind, details },
    });
    if (res.ok) notify(t("sent"), "ok");
    else notify(res.data?.error || `Error ${res.status}`, "err");
  }

  if (!user) return null;

  return (
    <main className="min-h-screen">
      <header className="sticky top-0 z-20 flex flex-wrap items-center justify-between gap-3 border-b border-border bg-background/80 px-6 py-3.5 backdrop-blur">
        <Brand />
        <div className="flex items-center gap-3">
          <div className="hidden text-right sm:block">
            <div className="text-sm leading-tight">{user.full_name}</div>
            <div className="text-[11px] text-[hsl(var(--champagne))]">{t("guest")}</div>
          </div>
          <ThemeToggle />
          <LangSwitcher />
          <Button
            variant="ghost"
            size="sm"
            onClick={() => {
              logout();
              router.replace("/");
            }}
          >
            <LogOut />
            <span className="hidden md:inline">{t("logout")}</span>
          </Button>
        </div>
      </header>

      <PageTransition className="mx-auto max-w-3xl space-y-6 p-6">
        <h1 className="font-display text-2xl">
          {t("welcome")}
          {stay ? `, ${stay.guest_name}` : ""}
        </h1>

        {missing ? (
          <EmptyState icon={BedDouble} title={t("no_access")} />
        ) : !stay ? (
          <Skeleton className="h-40 w-full" />
        ) : (
          <>
            <Card>
              <CardContent className="flex flex-wrap items-center gap-6 p-6">
                <div className="flex h-20 w-20 shrink-0 flex-col items-center justify-center rounded-xl bg-primary/15 text-[hsl(var(--champagne))]">
                  <BedDouble className="h-6 w-6" />
                  <span className="mt-1 text-2xl font-bold leading-none">{stay.room_no}</span>
                </div>
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="font-display text-xl capitalize">{stay.room_type}</span>
                    <Badge variant="info">{stay.status}</Badge>
                  </div>
                  <div className="text-sm text-muted-foreground">
                    {t("my_stay")} · {stay.floor}F · {t("rcpt_checkin")}: {new Date(stay.check_in).toLocaleDateString()}
                  </div>
                  <div className="text-sm text-muted-foreground">
                    ${stay.nightly_rate.toFixed(2)} / night
                  </div>
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardContent className="p-4">
                <div className="mb-3 text-sm font-medium">{t("quick_actions")}</div>
                <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
                  <Button variant="outline" className="justify-start" onClick={() => quickRequest("housekeeping", "")}>
                    <Sparkles />
                    {t("request_cleaning")}
                  </Button>
                  <Button variant="outline" className="justify-start" onClick={() => quickRequest("maintenance", "")}>
                    <Wrench />
                    {t("request_maintenance")}
                  </Button>
                  <Button
                    variant="outline"
                    className="justify-start"
                    onClick={() => {
                      const msg = window.prompt(t("message_desk"));
                      if (msg) quickRequest("message", msg);
                    }}
                  >
                    <MessageSquare />
                    {t("message_desk")}
                  </Button>
                  <Button variant="outline" className="justify-start" onClick={() => setFolioOpen(true)}>
                    <CreditCard />
                    {t("my_bill")}
                  </Button>
                  <Button variant="outline" className="justify-start" onClick={startCall}>
                    <Video />
                    {t("call_desk")}
                  </Button>
                </div>
              </CardContent>
            </Card>

            <section>
              <h2 className="mb-2 flex items-center gap-2 text-sm font-medium text-muted-foreground">
                <ReceiptIcon className="h-4 w-4" /> {t("your_charges")}
              </h2>
              {stay.charges.length === 0 ? (
                <EmptyState icon={ReceiptIcon} title={t("no_charges")} />
              ) : (
                <Card>
                  <CardContent className="p-4 text-sm">
                    {stay.charges.map((c, i) => (
                      <div
                        key={i}
                        className="flex justify-between border-b border-border/50 py-1.5 last:border-0"
                      >
                        <span className="text-muted-foreground">{c.description}</span>
                        <span className="font-medium">${c.amount.toFixed(2)}</span>
                      </div>
                    ))}
                  </CardContent>
                </Card>
              )}
            </section>

            <div className="grid gap-4 md:grid-cols-2">
              <OrderQuick roomNo={stay.room_no} token={token} notify={notify} t={t} />
              <ConciergeQuick roomNo={stay.room_no} token={token} notify={notify} t={t} onSent={load} />
            </div>
          </>
        )}
      </PageTransition>

      {folioOpen && stay && (
        <FolioModal roomNo={stay.room_no} onClose={() => setFolioOpen(false)} />
      )}
    </main>
  );
}

type QuickProps = {
  roomNo: number;
  token: string | null;
  notify: (text: string, kind?: "ok" | "err") => void;
  t: (k: string) => string;
};

function OrderQuick({ roomNo, token, notify, t }: QuickProps) {
  const [menu, setMenu] = useState<MenuItem[] | null>(null);
  const [cart, setCart] = useState<Record<string, number>>({});
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api("/roomservice/menu?available=true", { token }).then((r) => {
      if (r.ok) setMenu(r.data.menu);
    });
  }, [token]);

  const byCode = (code: string) => menu?.find((m) => m.code === code);
  const bump = (code: string, delta: number) =>
    setCart((c) => {
      const next = Math.max(0, (c[code] ?? 0) + delta);
      const copy = { ...c };
      if (next === 0) delete copy[code];
      else copy[code] = next;
      return copy;
    });

  const total = Object.entries(cart).reduce(
    (sum, [code, qty]) => sum + (byCode(code)?.price ?? 0) * qty,
    0
  );
  const count = Object.values(cart).reduce((a, b) => a + b, 0);

  async function place() {
    if (count === 0) return;
    const items: string[] = [];
    Object.entries(cart).forEach(([code, qty]) => {
      for (let i = 0; i < qty; i++) items.push(code);
    });
    setBusy(true);
    const res = await api("/roomservice/order", { method: "POST", token, body: { items } });
    setBusy(false);
    if (res.ok) {
      notify(`${t("portal_order")} → #${roomNo}`, "ok");
      setCart({});
    } else notify(res.data?.error || `Error ${res.status}`, "err");
  }

  return (
    <Card>
      <CardContent className="space-y-3 p-4">
        <div className="flex items-center gap-2 text-sm font-medium">
          <UtensilsCrossed className="h-4 w-4 text-[hsl(var(--champagne))]" /> {t("portal_order")}
        </div>

        {!menu ? (
          <Skeleton className="h-32 w-full" />
        ) : menu.length === 0 ? (
          <p className="py-4 text-center text-xs text-muted-foreground">{t("no_menu")}</p>
        ) : (
          <div className="max-h-56 space-y-1 overflow-y-auto pr-1">
            {menu.map((m) => (
              <div key={m.id} className="flex items-center gap-2 text-sm">
                <div className="flex-1">
                  <div className="font-medium">{m.name}</div>
                  <div className="text-xs text-muted-foreground">${m.price.toFixed(2)}</div>
                </div>
                {cart[m.code] ? (
                  <div className="flex items-center gap-1.5">
                    <Button variant="outline" size="icon-sm" onClick={() => bump(m.code, -1)}>
                      <Minus />
                    </Button>
                    <span className="w-5 text-center font-mono text-sm">{cart[m.code]}</span>
                    <Button variant="outline" size="icon-sm" onClick={() => bump(m.code, 1)}>
                      <Plus />
                    </Button>
                  </div>
                ) : (
                  <Button variant="secondary" size="sm" onClick={() => bump(m.code, 1)}>
                    <Plus />
                  </Button>
                )}
              </div>
            ))}
          </div>
        )}

        <div className="flex items-center justify-between border-t border-border pt-2 text-sm">
          <span className="text-muted-foreground">
            {t("total_lbl")}: <span className="font-semibold text-foreground">${total.toFixed(2)}</span>
          </span>
          <Button size="sm" disabled={busy || count === 0} onClick={place}>
            {t("place_order")}
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}

function ConciergeQuick({ roomNo, token, notify, t, onSent }: QuickProps & { onSent: () => void }) {
  const [kind, setKind] = useState("spa");
  const [details, setDetails] = useState("");
  const [busy, setBusy] = useState(false);

  async function send() {
    setBusy(true);
    const res = await api("/concierge/request", {
      method: "POST",
      token,
      body: { room_no: roomNo, kind, details },
    });
    setBusy(false);
    if (res.ok) {
      notify(`${t("portal_concierge")} → #${roomNo}`, "ok");
      setDetails("");
      onSent();
    } else notify(res.data?.error || `Error ${res.status}`, "err");
  }

  return (
    <Card>
      <CardContent className="space-y-3 p-4">
        <div className="flex items-center gap-2 text-sm font-medium">
          <BellRing className="h-4 w-4 text-[hsl(var(--champagne))]" /> {t("portal_concierge")}
        </div>
        <div>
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
        <Input
          value={details}
          onChange={(e) => setDetails(e.target.value)}
          placeholder={t("lbl_details")}
        />
        <Button size="sm" disabled={busy} onClick={send} className="w-full">
          {t("send")}
        </Button>
      </CardContent>
    </Card>
  );
}
