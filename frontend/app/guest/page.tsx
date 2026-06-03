"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  BedDouble,
  LogOut,
  UtensilsCrossed,
  BellRing,
  Receipt as ReceiptIcon,
} from "lucide-react";
import { useAuth } from "@/lib/auth";
import { useI18n } from "@/lib/i18n";
import { useToast } from "@/lib/toast";
import { api } from "@/lib/api";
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
import { cn } from "@/lib/utils";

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

const MENU = ["espresso", "cappuccino", "club_sandwich", "caesar_salad", "margherita_pizza", "tiramisu"];
const KINDS = ["spa", "restaurant", "transport", "wakeup", "other"];

export default function GuestPortalPage() {
  const { user, token, ready, logout } = useAuth();
  const { t } = useI18n();
  const { notify } = useToast();
  const router = useRouter();
  const [stay, setStay] = useState<Stay | null>(null);
  const [missing, setMissing] = useState(false);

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
  const [items, setItems] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);

  function toggle(code: string) {
    setItems((cur) => (cur.includes(code) ? cur.filter((c) => c !== code) : [...cur, code]));
  }

  async function send() {
    if (!items.length) return notify("Select at least one item", "err");
    setBusy(true);
    const res = await api("/roomservice/order", {
      method: "POST",
      token,
      body: { room_no: roomNo, items },
    });
    setBusy(false);
    if (res.ok) {
      notify(`${t("portal_order")} → #${roomNo}`, "ok");
      setItems([]);
    } else notify(res.data?.error || `Error ${res.status}`, "err");
  }

  return (
    <Card>
      <CardContent className="space-y-3 p-4">
        <div className="flex items-center gap-2 text-sm font-medium">
          <UtensilsCrossed className="h-4 w-4 text-[hsl(var(--champagne))]" /> {t("portal_order")}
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
        <Button size="sm" disabled={busy} onClick={send} className="w-full">
          {t("send")}
        </Button>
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
