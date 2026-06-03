"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { useAuth } from "@/lib/auth";
import { useI18n } from "@/lib/i18n";
import { useToast } from "@/lib/toast";
import { api } from "@/lib/api";
import { REALTIME } from "@/lib/config";
import LangSwitcher from "@/components/LangSwitcher";
import CheckinForm from "@/components/CheckinForm";
import OrderForm from "@/components/OrderForm";
import ReportForm from "@/components/ReportForm";
import ConciergeForm from "@/components/ConciergeForm";
import FolioModal from "@/components/FolioModal";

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
  stats: Stats;
};

const STATUS_STYLE: Record<string, string> = {
  clean: "border-l-emerald-500",
  occupied: "border-l-blue-500",
  dirty: "border-l-rose-500",
  cleaning: "border-l-amber-400",
  maintenance: "border-l-zinc-500",
};
const URGENCY_STYLE: Record<string, string> = {
  critical: "bg-rose-500/20 text-rose-300",
  high: "bg-orange-500/20 text-orange-300",
  normal: "bg-blue-500/20 text-blue-300",
  low: "bg-zinc-500/20 text-zinc-300",
};
const ACTION_BTN =
  "text-[11px] rounded-md bg-white/10 hover:bg-white/20 px-2 py-1 transition";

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
  }, [ready, user, router]);

  useEffect(() => {
    if (!token) return;
    let stop = false;
    let retry: ReturnType<typeof setTimeout>;
    const connect = () => {
      const ws = new WebSocket(`${REALTIME}/ws?token=${encodeURIComponent(token)}`);
      socketRef.current = ws;
      ws.onopen = () => setOnline(true);
      ws.onmessage = (e) => {
        const msg = JSON.parse(e.data);
        if (msg?.state) setState(msg.state);
      };
      ws.onclose = () => {
        setOnline(false);
        if (!stop) retry = setTimeout(connect, 2000);
      };
    };
    connect();
    return () => {
      stop = true;
      clearTimeout(retry);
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

  const canRooms = can("frontdesk:view") || can("housekeeping:view");
  const canOrders = can("roomservice:view");
  const canIssues = can("maintenance:view");
  const canConcierge = can("concierge:view");
  const anyPanel = canRooms || canOrders || canIssues || canConcierge;

  return (
    <main className="min-h-screen">
      <header className="sticky top-0 z-10 flex flex-wrap items-center justify-between gap-3 px-6 py-4 bg-panel/80 backdrop-blur border-b border-white/10">
        <div className="flex items-center gap-3">
          <span className="text-2xl">🏨</span>
          <div>
            <h1 className="font-display text-xl text-champagne leading-none">{t("app_title")}</h1>
            <p className="text-xs text-muted">{t("subtitle")}</p>
          </div>
        </div>
        <div className="flex items-center gap-3">
          <span
            className={`badge ${online ? "bg-emerald-500/20 text-emerald-300" : "bg-rose-500/20 text-rose-300"}`}
          >
            {online ? t("connected") : t("disconnected")}
          </span>
          <div className="text-right">
            <div className="text-sm">{user.full_name}</div>
            <div className="text-[11px] text-champagne">{user.role_label}</div>
          </div>
          {can("video:create") && (
            <button
              onClick={() => startCall("concierge")}
              className="text-xs rounded-lg bg-white/5 px-3 py-2 hover:bg-white/10"
            >
              📞 {t("call_concierge")}
            </button>
          )}
          {(can("reports:view") || can("audit:view") || can("settings:view")) && (
            <Link
              href="/admin"
              className="text-xs rounded-lg bg-white/5 px-3 py-2 hover:bg-white/10 text-champagne"
            >
              {t("admin")}
            </Link>
          )}
          <LangSwitcher />
          <button
            onClick={() => {
              logout();
              router.replace("/");
            }}
            className="text-xs rounded-lg bg-white/5 px-3 py-2 hover:bg-white/10"
          >
            {t("logout")}
          </button>
        </div>
      </header>

      <div className="p-6 max-w-7xl mx-auto space-y-7">
        {can("video:create") && state && (state.calls ?? []).length > 0 && (
          <div className="space-y-2">
            {(state.calls ?? []).map((c) => (
              <div
                key={c.room}
                className="card p-3 flex items-center gap-3 border-l-4 border-l-emerald-500"
              >
                <span className="text-lg animate-pulse">📞</span>
                <span className="flex-1 text-sm">
                  {t("incoming_call")} <b>{c.caller_name}</b> → {c.target_role}
                </span>
                <button
                  onClick={() => joinCall(c.room)}
                  className="rounded-lg bg-emerald-600 text-white text-xs px-3 py-1.5 hover:brightness-110"
                >
                  {t("join")}
                </button>
              </div>
            ))}
          </div>
        )}
        {!anyPanel && <div className="card p-8 text-center text-muted">{t("no_access")}</div>}
        {anyPanel && state && <StatsRow stats={state.stats} t={t} />}

        {canRooms && state && (
          <Section title={t("rooms")}>
            {can("frontdesk:create") && <CheckinForm />}
            <div className="grid grid-cols-[repeat(auto-fill,minmax(155px,1fr))] gap-3">
              {state.rooms.map((r) => (
                <div
                  key={r.room_no}
                  className={`card p-3 border-l-4 ${STATUS_STYLE[r.status] ?? "border-l-zinc-500"}`}
                >
                  <div className="flex items-center justify-between">
                    <span className="text-xl font-bold">{r.room_no}</span>
                    <span className="badge bg-white/10 text-ivory">{r.status}</span>
                  </div>
                  <div className="text-xs text-muted capitalize mt-1">
                    {r.room_type} · {r.floor}F
                  </div>
                  <div className="text-[13px] mt-1.5 min-h-[18px]">
                    {r.status === "occupied" && r.guest_name ? `👤 ${r.guest_name}` : ""}
                  </div>
                  <div className="mt-2 flex gap-1.5">
                    {r.status === "occupied" && can("frontdesk:update") && (
                      <button
                        className={ACTION_BTN}
                        onClick={() =>
                          act(`/reception/checkout/${r.room_no}`, { extras: [] },
                            `${t("act_checkout")} ${r.room_no}`)
                        }
                      >
                        {t("act_checkout")}
                      </button>
                    )}
                    {r.status === "dirty" && can("housekeeping:update") && (
                      <button
                        className={ACTION_BTN}
                        onClick={() =>
                          act(`/housekeeping/clean/${r.room_no}`, null,
                            `${t("act_clean")} ${r.room_no}`)
                        }
                      >
                        {t("act_clean")}
                      </button>
                    )}
                    {r.status === "occupied" && can("billing:view") && (
                      <button className={ACTION_BTN} onClick={() => setFolioRoom(r.room_no)}>
                        {t("folio")}
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </Section>
        )}

        <div className="grid lg:grid-cols-2 gap-7">
          {canOrders && state && (
            <Section title={t("orders")}>
              {can("roomservice:create") && <OrderForm />}
              {state.orders.length === 0 ? (
                <Empty text={t("no_orders")} />
              ) : (
                <div className="space-y-2">
                  {state.orders.map((o) => (
                    <div key={o.order_id} className="card p-3 flex items-center gap-3 text-sm">
                      <span className="font-mono text-xs bg-onyx px-2 py-0.5 rounded">
                        #{o.room_no}
                      </span>
                      <span className="flex-1 truncate text-muted">{o.items.join(", ")}</span>
                      <span className="badge bg-blue-500/20 text-blue-300">{o.status}</span>
                      <span className="font-semibold text-emerald-300">${o.total.toFixed(2)}</span>
                      {o.status !== "delivered" && can("roomservice:update") && (
                        <button
                          className={ACTION_BTN}
                          onClick={() =>
                            act(`/roomservice/order/${o.order_id}/advance`, null, t("act_advance"))
                          }
                        >
                          {t("act_advance")}
                        </button>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </Section>
          )}

          {canIssues && state && (
            <Section title={t("issues")}>
              {can("maintenance:create") && <ReportForm />}
              {state.issues.length === 0 ? (
                <Empty text={t("no_issues")} />
              ) : (
                <div className="space-y-2">
                  {state.issues.map((i) => (
                    <div key={i.issue_id} className="card p-3 flex items-center gap-3 text-sm">
                      <span className={`badge ${URGENCY_STYLE[i.urgency] ?? ""}`}>{i.urgency}</span>
                      <span className="font-mono text-xs bg-onyx px-2 py-0.5 rounded">
                        #{i.room_no}
                      </span>
                      <span className="flex-1 capitalize text-muted">
                        {i.status.replace("_", " ")}
                      </span>
                      <span className="text-xs">{i.technician ?? "—"}</span>
                      {i.status === "in_progress" && can("maintenance:update") && (
                        <button
                          className={ACTION_BTN}
                          onClick={() =>
                            act(`/maintenance/resolve/${i.issue_id}`, null, t("act_resolve"))
                          }
                        >
                          {t("act_resolve")}
                        </button>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </Section>
          )}
        </div>

        {canConcierge && state && (
          <Section title={t("concierge")}>
            {can("concierge:create") && <ConciergeForm />}
            {(state.concierge ?? []).length === 0 ? (
              <Empty text={t("no_concierge")} />
            ) : (
              <div className="grid md:grid-cols-2 gap-2">
                {(state.concierge ?? []).map((c) => (
                  <div key={c.request_id} className="card p-3 flex items-center gap-3 text-sm">
                    <span className="badge bg-white/10 text-ivory capitalize">{c.kind}</span>
                    <span className="font-mono text-xs bg-onyx px-2 py-0.5 rounded">
                      #{c.room_no}
                    </span>
                    <span className="flex-1 truncate text-muted">{c.details || "—"}</span>
                    <span className="badge bg-blue-500/20 text-blue-300">
                      {c.status.replace("_", " ")}
                    </span>
                    {c.status !== "done" && can("concierge:update") && (
                      <button
                        className={ACTION_BTN}
                        onClick={() =>
                          act(`/concierge/request/${c.request_id}/advance`, null, t("act_advance"))
                        }
                      >
                        {t("act_advance")}
                      </button>
                    )}
                  </div>
                ))}
              </div>
            )}
          </Section>
        )}
      </div>

      {folioRoom !== null && (
        <FolioModal roomNo={folioRoom} onClose={() => setFolioRoom(null)} />
      )}
    </main>
  );
}

function StatsRow({ stats, t }: { stats: Stats; t: (k: string) => string }) {
  const cards: [string, string, string][] = [
    ["total_rooms", t("total_rooms"), "border-t-zinc-500"],
    ["occupied", t("occupied"), "border-t-blue-500"],
    ["available", t("available"), "border-t-emerald-500"],
    ["dirty_or_cleaning", t("cleaning"), "border-t-rose-500"],
    ["open_issues", t("open_issues"), "border-t-orange-500"],
    ["active_orders", t("active_orders"), "border-t-blue-500"],
  ];
  return (
    <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
      {cards.map(([key, label, border]) => (
        <div key={key} className={`card p-4 border-t-4 ${border}`}>
          <div className="text-3xl font-bold">{stats[key] ?? 0}</div>
          <div className="text-xs text-muted mt-1">{label}</div>
        </div>
      ))}
    </div>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section>
      <h2 className="text-sm text-muted border-b border-white/10 pb-2 mb-3">{title}</h2>
      {children}
    </section>
  );
}

function Empty({ text }: { text: string }) {
  return <div className="card p-6 text-center text-muted text-sm">{text}</div>;
}
