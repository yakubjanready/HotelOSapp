"use client";

import { useEffect, useRef, useState } from "react";
import {
  Sparkles,
  Wrench,
  Coffee,
  Wifi,
  WifiOff,
  AlertTriangle,
  Users,
} from "lucide-react";
import { useAuth } from "@/lib/auth";
import { useI18n } from "@/lib/i18n";
import { REALTIME } from "@/lib/config";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { EmptyState } from "@/components/ui/empty-state";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";

type Activity = {
  user_id: string | null;
  name: string;
  role: string;
  role_label: string;
  online: boolean;
  action: "cleaning" | "repair" | "idle";
  room_no: number | null;
  since: string | null;
  deadline: string | null;
  overdue: boolean;
};

function ago(iso: string | null) {
  if (!iso) return "—";
  const mins = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000));
  if (mins < 1) return "now";
  if (mins < 60) return `${mins}m`;
  return `${Math.floor(mins / 60)}h ${mins % 60}m`;
}

const ACTION_ICON = { cleaning: Sparkles, repair: Wrench, idle: Coffee } as const;
const ACTION_VARIANT = { cleaning: "warning", repair: "info", idle: "neutral" } as const;

export default function StaffActivityBoard() {
  const { token } = useAuth();
  const { t } = useI18n();
  const [board, setBoard] = useState<Activity[] | null>(null);
  const [live, setLive] = useState(false);
  const socketRef = useRef<WebSocket | null>(null);

  useEffect(() => {
    if (!token) return;
    let stop = false;
    let retry: ReturnType<typeof setTimeout>;
    let ping: ReturnType<typeof setInterval>;

    const connect = () => {
      const ws = new WebSocket(`${REALTIME}/ws?token=${encodeURIComponent(token)}`);
      socketRef.current = ws;
      ws.onopen = () => {
        setLive(true);
        // Heartbeat keeps our presence alive and refreshes the board.
        ping = setInterval(() => ws.readyState === WebSocket.OPEN && ws.send("ping"), 20000);
      };
      ws.onmessage = (e) => {
        const msg = JSON.parse(e.data);
        if (msg?.type === "activity") setBoard(msg.board);
      };
      ws.onclose = () => {
        setLive(false);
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

  const rows = board ?? [];

  return (
    <Card className="overflow-hidden p-0">
      <div className="flex items-center justify-between border-b border-border p-4">
        <div className="flex items-center gap-2 text-sm font-medium">
          <Users className="h-4 w-4 text-[hsl(var(--champagne))]" />
          {t("activity_board")}
        </div>
        <Badge variant={live ? "success" : "danger"}>
          {live ? <Wifi className="h-3 w-3" /> : <WifiOff className="h-3 w-3" />}
          {live ? t("connected") : t("disconnected")}
        </Badge>
      </div>

      {board === null ? (
        <p className="p-6 text-center text-sm text-muted-foreground">…</p>
      ) : rows.length === 0 ? (
        <EmptyState icon={Users} title={t("no_activity")} />
      ) : (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>{t("staff")}</TableHead>
              <TableHead>{t("role")}</TableHead>
              <TableHead>{t("act_action")}</TableHead>
              <TableHead>{t("lbl_room")}</TableHead>
              <TableHead>{t("act_since")}</TableHead>
              <TableHead>{t("rcpt_checkout")}</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map((r, i) => {
              const Icon = ACTION_ICON[r.action];
              const overdue =
                r.overdue ||
                (r.action === "cleaning" &&
                  r.deadline != null &&
                  Date.now() > new Date(r.deadline).getTime());
              return (
                <TableRow key={`${r.user_id ?? r.name}-${i}`}>
                  <TableCell>
                    <div className="flex items-center gap-2">
                      <span
                        className={`h-2 w-2 rounded-full ${
                          r.online ? "bg-emerald-500" : "bg-zinc-500"
                        }`}
                        title={r.online ? t("online") : t("offline")}
                      />
                      <span className="font-medium">{r.name}</span>
                    </div>
                  </TableCell>
                  <TableCell className="text-muted-foreground">{r.role_label}</TableCell>
                  <TableCell>
                    <Badge variant={ACTION_VARIANT[r.action]} className="gap-1 capitalize">
                      <Icon className="h-3 w-3" />
                      {r.action}
                    </Badge>
                  </TableCell>
                  <TableCell className="font-mono text-xs">
                    {r.room_no != null ? `#${r.room_no}` : "—"}
                  </TableCell>
                  <TableCell className="text-muted-foreground">{ago(r.since)}</TableCell>
                  <TableCell>
                    {r.deadline ? (
                      overdue ? (
                        <Badge variant="danger" className="gap-1">
                          <AlertTriangle className="h-3 w-3" />
                          {t("overdue")}
                        </Badge>
                      ) : (
                        <span className="text-xs text-muted-foreground">
                          {new Date(r.deadline).toLocaleTimeString([], {
                            hour: "2-digit",
                            minute: "2-digit",
                          })}
                        </span>
                      )
                    ) : (
                      "—"
                    )}
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      )}
    </Card>
  );
}
