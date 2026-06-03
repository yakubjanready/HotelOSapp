"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import {
  Wifi,
  WifiOff,
  Phone,
  PhoneCall,
  LogOut,
  Gauge,
  User,
  BedDouble,
  DoorOpen,
  Building2,
  Sparkles,
  Wrench,
  UtensilsCrossed,
  Receipt,
  ArrowRight,
  ConciergeBell,
  Inbox,
  type LucideIcon,
} from "lucide-react";
import { useAuth } from "@/lib/auth";
import { useI18n } from "@/lib/i18n";
import { useToast } from "@/lib/toast";
import { api } from "@/lib/api";
import { REALTIME } from "@/lib/config";
import LangSwitcher from "@/components/LangSwitcher";
import { ThemeToggle } from "@/components/theme-toggle";
import { Brand } from "@/components/brand";
import CheckinForm from "@/components/CheckinForm";
import OrderForm from "@/components/OrderForm";
import ReportForm from "@/components/ReportForm";
import ConciergeForm from "@/components/ConciergeForm";
import MenuManager from "@/components/MenuManager";
import CleaningTasks, { type CleaningTask } from "@/components/CleaningTasks";
import ClockWidget from "@/components/ClockWidget";
import ResolveButton from "@/components/ResolveButton";
import { BookingList } from "@/components/ConsoleLists";
import FolioModal from "@/components/FolioModal";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge, type BadgeProps } from "@/components/ui/badge";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState } from "@/components/ui/empty-state";
import { Stagger, StaggerItem, CountUp, Highlight } from "@/components/ui/motion";
import { cn } from "@/lib/utils";

type Room = {
  room_no: number;
  room_type: string;
  floor: number;
  status: string;
  last_cleaned_at: string | null;
  guest_name: string | null;
};
type Order = { order_id: string; room_no: number; items: string[]; status: string; total: number };
type Issue = {
  issue_id: string;
  room_no: number;
  urgency: string;
  priority: number;
  status: string;
  technician: string | null;
};
type Concierge = {
  request_id: string;
  room_no: number;
  kind: string;
  status: string;
  details: string;
};
type Call = { room: string; caller_name: string; target_role: string };
type Stats = Record<string, number>;
type State = {
  rooms: Room[];
  orders: Order[];
  issues: Issue[];
  concierge: Concierge[];
  calls: Call[];
  tasks: CleaningTask[];
  stats: Stats;
};

type Variant = NonNullable<BadgeProps["variant"]>;

const STATUS_BORDER: Record<string, string> = {
  clean: "border-l-emerald-500",
  occupied: "border-l-blue-500",
  dirty: "border-l-rose-500",
  cleaning: "border-l-amber-400",
  maintenance: "border-l-zinc-500",
};
const STATUS_BADGE: Record<string, Variant> = {
  clean: "success",
  occupied: "info",
  dirty: "danger",
  cleaning: "warning",
  maintenance: "neutral",
};
const URGENCY_BADGE: Record<string, Variant> = {
  critical: "danger",
  high: "warning",
  normal: "info",
  low: "neutral",
};

export default function DashboardPage() {
  const { user, token, ready, logout, can } = useAuth();
  const { t } = useI18n();
  const { notify } = useToast();
  const router = useRouter();
  const [state, setState] = useState<State | null>(null);
  const [online, setOnline] = useState(false);
  const [folioRoom, setFolioRoom] = useState<number | null>(null);
  const socketRef = useRef<WebSocket | null>(null);

  useEffect(() => {
    if (ready && !user) router.replace("/");
    // Guests have their own portal — keep them out of the operations console.
    if (ready && user && user.role === "guest") router.replace("/guest");
  }, [ready, user, router]);

  useEffect(() => {
    if (!token) return;
    let stop = false;
    let retry: ReturnType<typeof setTimeout>;
    let ping: ReturnType<typeof setInterval>;
    const connect = () => {
      const ws = new WebSocket(`${REALTIME}/ws?token=${encodeURIComponent(token)}`);
      socketRef.current = ws;
      ws.onopen = () => {
        setOnline(true);
        // Heartbeat keeps this staff member's presence alive on the activity board.
        ping = setInterval(() => ws.readyState === WebSocket.OPEN && ws.send("ping"), 20000);
      };
      ws.onmessage = (e) => {
        const msg = JSON.parse(e.data);
        if (msg?.state) setState(msg.state);
      };
      ws.onclose = () => {
        setOnline(false);
        clearInterval(ping);
        if (!stop) retry = setTimeout(connect, 2000);
      };
    };
    connect();
    return () => {
      stop = true;
      clearTimeout(retry);
      clearInterval(ping);
      socketRef.current?.close();
    };
  }, [token]);

  if (!user) return null;

  async function act(path: string, body: unknown, okMsg: string) {
    const res = await api(path, { method: "POST", body, token });
    if (res.ok) notify(okMsg, "ok");
    else notify(res.data?.error || `Error ${res.status}`, "err");
  }

  async function startCall(target: string) {
    const res = await api("/video/call", { method: "POST", token, body: { target_role: target } });
    if (res.ok) {
      sessionStorage.setItem("hotelos.call", JSON.stringify(res.data));
      router.push("/call");
    } else notify(res.data?.error || `Error ${res.status}`, "err");
  }

  async function joinCall(room: string) {
    const res = await api("/video/token", { method: "POST", token, body: { room } });
    if (res.ok) {
      sessionStorage.setItem("hotelos.call", JSON.stringify(res.data));
      router.push("/call");
    } else notify(res.data?.error || `Error ${res.status}`, "err");
  }

  const initials = user.full_name
    .split(" ")
    .map((p) => p[0])
    .slice(0, 2)
    .join("")
    .toUpperCase();

  // Focused, per-role panels: each operational role sees only what it acts on.
  const role = user.role;
  const FOCUSED = ["housekeeper", "technician", "room_service", "concierge", "receptionist"];
  const isFocused = FOCUSED.includes(role);
  const isCleaner = role === "housekeeper";
  const isReception = role === "receptionist";
  const panelSub = isFocused ? t(`panel_${role}`) : t("subtitle");

  const canRooms = (isReception || !isFocused) && (can("frontdesk:view") || can("housekeeping:view"));
  const canOrders = can("roomservice:view");
  const canIssues = can("maintenance:view");
  const canConcierge = can("concierge:view");
  const showStats = isReception || !isFocused;
  const anyPanel = canRooms || canOrders || canIssues || canConcierge || can("housekeeping:view");

  return (
    <main className="min-h-screen">
      <header className="sticky top-0 z-20 flex flex-wrap items-center justify-between gap-3 border-b border-border bg-background/80 px-6 py-3.5 backdrop-blur">
        <Brand />
        <div className="flex items-center gap-3">
          <Badge variant={online ? "success" : "danger"}>
            {online ? <Wifi className="h-3 w-3" /> : <WifiOff className="h-3 w-3" />}
            {online ? t("connected") : t("disconnected")}
          </Badge>
          <div className="flex items-center gap-2.5">
            <Avatar>
              <AvatarFallback>{initials}</AvatarFallback>
            </Avatar>
            <div className="hidden text-right sm:block">
              <div className="text-sm leading-tight">{user.full_name}</div>
              <div className="text-[11px] text-[hsl(var(--champagne))]">{user.role_label}</div>
            </div>
          </div>
          {can("video:create") && (
            <Button variant="outline" size="sm" onClick={() => startCall("concierge")}>
              <Phone />
              <span className="hidden md:inline">{t("call_concierge")}</span>
            </Button>
          )}
          {(can("reports:view") || can("audit:view") || can("settings:view")) && (
            <Button variant="outline" size="sm" asChild>
              <Link href="/admin">
                <Gauge />
                <span className="hidden md:inline">{t("admin")}</span>
              </Link>
            </Button>
          )}
          {can("attendance:create") && <ClockWidget />}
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

      <div className="mx-auto max-w-7xl space-y-7 p-6">
        <div>
          <h1 className="font-display text-2xl leading-tight">{user.role_label}</h1>
          <p className="text-sm text-muted-foreground">{panelSub}</p>
        </div>

        {can("video:create") && (state?.calls?.length ?? 0) > 0 && (
          <div className="space-y-2">
            {(state?.calls ?? []).map((c) => (
              <Card
                key={c.room}
                className="flex items-center gap-3 border-l-4 border-l-emerald-500 p-3"
              >
                <PhoneCall className="h-5 w-5 animate-pulse text-emerald-500" />
                <span className="flex-1 text-sm">
                  {t("incoming_call")} <b>{c.caller_name}</b> → {c.target_role}
                </span>
                <Button
                  size="sm"
                  className="bg-emerald-600 text-white hover:bg-emerald-600/90"
                  onClick={() => joinCall(c.room)}
                >
                  {t("join")}
                </Button>
              </Card>
            ))}
          </div>
        )}

        {!anyPanel && (
          <EmptyState icon={Inbox} title={t("no_access")} />
        )}

        {showStats && anyPanel && (state ? <StatsRow stats={state.stats} t={t} /> : <StatsSkeleton />)}

        {canRooms && (
          <Section title={t("rooms")}>
            {can("frontdesk:create") && <CheckinForm />}
            {!state ? (
              <CardGridSkeleton />
            ) : (
              <Stagger className="grid grid-cols-[repeat(auto-fill,minmax(160px,1fr))] gap-3">
                {state.rooms.map((r) => (
                  <StaggerItem key={r.room_no}>
                    <Highlight trigger={`${r.status}-${r.guest_name ?? ""}`}>
                      <Card
                        className={cn(
                          "border-l-4 p-3",
                          STATUS_BORDER[r.status] ?? "border-l-zinc-500"
                        )}
                      >
                        <div className="flex items-center justify-between">
                          <span className="text-xl font-bold">{r.room_no}</span>
                          <Badge variant={STATUS_BADGE[r.status] ?? "neutral"}>
                            {r.status}
                          </Badge>
                        </div>
                        <div className="mt-1 text-xs capitalize text-muted-foreground">
                          {r.room_type} · {r.floor}F
                        </div>
                        <div className="mt-1.5 flex min-h-[18px] items-center gap-1 text-[13px]">
                          {r.status === "occupied" && r.guest_name && (
                            <>
                              <User className="h-3.5 w-3.5 text-muted-foreground" />
                              {r.guest_name}
                            </>
                          )}
                        </div>
                        <div className="mt-2 flex flex-wrap gap-1.5">
                          {r.status === "occupied" && can("frontdesk:update") && (
                            <Button
                              variant="secondary"
                              size="sm"
                              onClick={() =>
                                act(
                                  `/reception/checkout/${r.room_no}`,
                                  { extras: [] },
                                  `${t("act_checkout")} ${r.room_no}`
                                )
                              }
                            >
                              {t("act_checkout")}
                            </Button>
                          )}
                          {r.status === "dirty" && can("housekeeping:update") && (
                            <Button
                              variant="secondary"
                              size="sm"
                              onClick={() =>
                                act(
                                  `/housekeeping/clean/${r.room_no}`,
                                  null,
                                  `${t("act_clean")} ${r.room_no}`
                                )
                              }
                            >
                              <Sparkles />
                              {t("act_clean")}
                            </Button>
                          )}
                          {r.status === "occupied" && can("billing:view") && (
                            <Button
                              variant="secondary"
                              size="sm"
                              onClick={() => setFolioRoom(r.room_no)}
                            >
                              <Receipt />
                              {t("folio")}
                            </Button>
                          )}
                        </div>
                      </Card>
                    </Highlight>
                  </StaggerItem>
                ))}
              </Stagger>
            )}
          </Section>
        )}

        {state && can("housekeeping:view") &&
          (can("housekeeping:update") && !can("housekeeping:create") ? (
            <Section title={t("rooms_to_clean")}>
              <CleaningTasks
                tasks={state.tasks ?? []}
                mode="queue"
                myId={user.id}
                token={token}
                notify={notify}
              />
            </Section>
          ) : (
            <Section title={t("all_tasks_title")}>
              <CleaningTasks
                tasks={state.tasks ?? []}
                mode="all"
                myId={user.id}
                token={token}
                notify={notify}
              />
            </Section>
          ))}

        {can("roomservice:update") && (
          <Section title={t("menu")}>
            <MenuManager />
          </Section>
        )}

        <div className="grid gap-7 lg:grid-cols-2">
          {canOrders && (
            <Section title={t("orders")}>
              {can("roomservice:create") && <OrderForm />}
              {!state ? (
                <ListSkeleton />
              ) : state.orders.length === 0 ? (
                <EmptyState icon={UtensilsCrossed} title={t("no_orders")} />
              ) : (
                <div className="space-y-2">
                  {state.orders.map((o) => (
                    <Highlight key={o.order_id} trigger={o.status}>
                      <Card className="flex items-center gap-3 p-3 text-sm">
                        <RoomTag no={o.room_no} />
                        <span className="flex-1 truncate text-muted-foreground">
                          {o.items.join(", ")}
                        </span>
                        <Badge variant="info">{o.status}</Badge>
                        <span className="font-semibold text-emerald-500 dark:text-emerald-300">
                          ${o.total.toFixed(2)}
                        </span>
                        {o.status !== "delivered" && can("roomservice:update") && (
                          <Button
                            variant="secondary"
                            size="sm"
                            onClick={() =>
                              act(`/roomservice/order/${o.order_id}/advance`, null, t("act_advance"))
                            }
                          >
                            {t("act_advance")}
                            <ArrowRight />
                          </Button>
                        )}
                      </Card>
                    </Highlight>
                  ))}
                </div>
              )}
            </Section>
          )}

          {canIssues && (
            <Section title={role === "technician" ? t("work_orders") : t("issues")}>
              {can("maintenance:create") && <ReportForm />}
              {!state ? (
                <ListSkeleton />
              ) : state.issues.length === 0 ? (
                <EmptyState icon={Wrench} title={t("no_issues")} />
              ) : (
                <div className="space-y-2">
                  {state.issues.map((i) => (
                    <Highlight key={i.issue_id} trigger={`${i.status}-${i.technician ?? ""}`}>
                      <Card className="flex items-center gap-3 p-3 text-sm">
                        <Badge variant={URGENCY_BADGE[i.urgency] ?? "neutral"}>{i.urgency}</Badge>
                        <RoomTag no={i.room_no} />
                        <span className="flex-1 capitalize text-muted-foreground">
                          {i.status.replace("_", " ")}
                        </span>
                        <span className="text-xs">{i.technician ?? "—"}</span>
                        {i.status === "in_progress" && can("maintenance:update") && (
                          <ResolveButton issueId={i.issue_id} />
                        )}
                      </Card>
                    </Highlight>
                  ))}
                </div>
              )}
            </Section>
          )}
        </div>

        {canConcierge && (
          <Section title={t("concierge")}>
            {can("concierge:create") && <ConciergeForm />}
            {!state ? (
              <ListSkeleton />
            ) : (state.concierge ?? []).length === 0 ? (
              <EmptyState icon={ConciergeBell} title={t("no_concierge")} />
            ) : (
              <div className="grid gap-2 md:grid-cols-2">
                {(state.concierge ?? []).map((c) => (
                  <Highlight key={c.request_id} trigger={c.status}>
                    <Card className="flex items-center gap-3 p-3 text-sm">
                      <Badge variant="neutral" className="capitalize">
                        {c.kind}
                      </Badge>
                      <RoomTag no={c.room_no} />
                      <span className="flex-1 truncate text-muted-foreground">
                        {c.details || "—"}
                      </span>
                      <Badge variant="info">{c.status.replace("_", " ")}</Badge>
                      {c.status !== "done" && can("concierge:update") && (
                        <Button
                          variant="secondary"
                          size="sm"
                          onClick={() =>
                            act(`/concierge/request/${c.request_id}/advance`, null, t("act_advance"))
                          }
                        >
                          {t("act_advance")}
                          <ArrowRight />
                        </Button>
                      )}
                    </Card>
                  </Highlight>
                ))}
              </div>
            )}
          </Section>
        )}

        {isReception && (
          <Section title={t("bookings")}>
            <BookingList />
          </Section>
        )}
      </div>

      {folioRoom !== null && (
        <FolioModal roomNo={folioRoom} onClose={() => setFolioRoom(null)} />
      )}
    </main>
  );
}

function RoomTag({ no }: { no: number }) {
  return (
    <span className="rounded bg-muted px-2 py-0.5 font-mono text-xs text-muted-foreground">
      #{no}
    </span>
  );
}

function StatsRow({ stats, t }: { stats: Stats; t: (k: string) => string }) {
  const cards: [string, string, LucideIcon, string][] = [
    ["total_rooms", t("total_rooms"), Building2, "text-zinc-400"],
    ["occupied", t("occupied"), BedDouble, "text-blue-400"],
    ["available", t("available"), DoorOpen, "text-emerald-400"],
    ["dirty_or_cleaning", t("cleaning"), Sparkles, "text-rose-400"],
    ["open_issues", t("open_issues"), Wrench, "text-orange-400"],
    ["active_orders", t("active_orders"), UtensilsCrossed, "text-blue-400"],
  ];
  return (
    <Stagger className="grid grid-cols-2 gap-3 md:grid-cols-3 lg:grid-cols-6">
      {cards.map(([key, label, Icon, color]) => (
        <StaggerItem key={key}>
          <Card className="p-4">
            <div className="flex items-center justify-between">
              <CountUp value={stats[key] ?? 0} className="text-3xl font-bold" />
              <Icon className={cn("h-5 w-5", color)} />
            </div>
            <div className="mt-1 text-xs text-muted-foreground">{label}</div>
          </Card>
        </StaggerItem>
      ))}
    </Stagger>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section>
      <h2 className="mb-3 border-b border-border pb-2 text-sm font-medium text-muted-foreground">
        {title}
      </h2>
      {children}
    </section>
  );
}

function StatsSkeleton() {
  return (
    <div className="grid grid-cols-2 gap-3 md:grid-cols-3 lg:grid-cols-6">
      {Array.from({ length: 6 }).map((_, i) => (
        <Skeleton key={i} className="h-[88px] w-full" />
      ))}
    </div>
  );
}

function CardGridSkeleton() {
  return (
    <div className="grid grid-cols-[repeat(auto-fill,minmax(160px,1fr))] gap-3">
      {Array.from({ length: 8 }).map((_, i) => (
        <Skeleton key={i} className="h-[124px] w-full" />
      ))}
    </div>
  );
}

function ListSkeleton() {
  return (
    <div className="space-y-2">
      {Array.from({ length: 4 }).map((_, i) => (
        <Skeleton key={i} className="h-[52px] w-full" />
      ))}
    </div>
  );
}
