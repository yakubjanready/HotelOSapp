"use client";

import { useCallback, useEffect, useState } from "react";
import { Trophy, Clock, AlertTriangle, Star } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useToast } from "@/lib/toast";
import { useI18n } from "@/lib/i18n";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { Input, Label } from "@/components/ui/input";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";

type Leader = {
  user_id: string;
  name: string;
  completed: number;
  avg_minutes: number | null;
  on_time_pct: number | null;
  overdue: number;
};
type Shift = {
  id: string;
  staff_name: string;
  role: string;
  clock_in: string;
  clock_out: string | null;
  reason: string | null;
};
type Warning = {
  id: string;
  staff_name: string;
  issued_by_name: string;
  message: string;
  at: string;
};

function hm(iso: string | null) {
  return iso ? new Date(iso).toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }) : "—";
}

export default function TeamPanel() {
  const { token, can } = useAuth();
  const { notify } = useToast();
  const { t } = useI18n();
  const [board, setBoard] = useState<Leader[] | null>(null);
  const [shifts, setShifts] = useState<Shift[]>([]);
  const [warnings, setWarnings] = useState<Warning[]>([]);
  const [target, setTarget] = useState<Leader | null>(null);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  const canWarn = can("warnings:create");

  const load = useCallback(async () => {
    const [lb, sh, wr] = await Promise.all([
      api("/leaderboard", { token }),
      api("/shifts", { token }),
      can("warnings:view") ? api("/warnings", { token }) : Promise.resolve({ ok: false } as never),
    ]);
    if (lb.ok) setBoard(lb.data.leaderboard);
    if (sh.ok) setShifts(sh.data.shifts);
    if (wr.ok) setWarnings(wr.data.warnings);
  }, [token, can]);

  useEffect(() => {
    load();
  }, [load]);

  async function submitWarning(e: React.FormEvent) {
    e.preventDefault();
    if (!target) return;
    setBusy(true);
    const res = await api("/warnings", {
      method: "POST",
      token,
      body: { user_id: target.user_id, message },
    });
    setBusy(false);
    if (res.ok) {
      notify(t("issue_warning"), "ok");
      setTarget(null);
      setMessage("");
      load();
    } else notify(res.data?.error || `Error ${res.status}`, "err");
  }

  return (
    <div className="space-y-6">
      {/* Leaderboard */}
      <Card className="overflow-hidden p-0">
        <div className="flex items-center gap-2 border-b border-border p-4 text-sm font-medium">
          <Trophy className="h-4 w-4 text-[hsl(var(--champagne))]" />
          {t("leaderboard")}
        </div>
        {!board ? (
          <div className="space-y-2 p-4">
            {Array.from({ length: 3 }).map((_, i) => (
              <Skeleton key={i} className="h-9 w-full" />
            ))}
          </div>
        ) : board.length === 0 ? (
          <p className="p-6 text-center text-sm text-muted-foreground">{t("no_tasks")}</p>
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="w-10">#</TableHead>
                <TableHead>{t("staff")}</TableHead>
                <TableHead>{t("completed_tasks")}</TableHead>
                <TableHead>{t("avg_time")}</TableHead>
                <TableHead>{t("on_time")}</TableHead>
                <TableHead>{t("overdue")}</TableHead>
                {canWarn && <TableHead className="text-right">{t("warn")}</TableHead>}
              </TableRow>
            </TableHeader>
            <TableBody>
              {board.map((r, i) => (
                <TableRow key={r.user_id}>
                  <TableCell>
                    {i === 0 ? (
                      <Star className="h-4 w-4 fill-current text-[hsl(var(--champagne))]" />
                    ) : (
                      <span className="text-muted-foreground">{i + 1}</span>
                    )}
                  </TableCell>
                  <TableCell className="font-medium">{r.name}</TableCell>
                  <TableCell>{r.completed}</TableCell>
                  <TableCell className="text-muted-foreground">
                    {r.avg_minutes != null ? `${r.avg_minutes}m` : "—"}
                  </TableCell>
                  <TableCell>
                    {r.on_time_pct != null ? (
                      <Badge variant={r.on_time_pct >= 80 ? "success" : "warning"}>
                        {r.on_time_pct}%
                      </Badge>
                    ) : (
                      "—"
                    )}
                  </TableCell>
                  <TableCell>
                    {r.overdue > 0 ? (
                      <Badge variant="danger">{r.overdue}</Badge>
                    ) : (
                      <span className="text-muted-foreground">0</span>
                    )}
                  </TableCell>
                  {canWarn && (
                    <TableCell className="text-right">
                      <Button variant="outline" size="sm" onClick={() => setTarget(r)}>
                        <AlertTriangle />
                        {t("warn")}
                      </Button>
                    </TableCell>
                  )}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </Card>

      <div className="grid gap-6 lg:grid-cols-2">
        {/* Attendance */}
        <Card className="overflow-hidden p-0">
          <div className="flex items-center gap-2 border-b border-border p-4 text-sm font-medium">
            <Clock className="h-4 w-4 text-[hsl(var(--champagne))]" />
            {t("shifts_log")}
          </div>
          {shifts.length === 0 ? (
            <p className="p-6 text-center text-sm text-muted-foreground">{t("no_shifts")}</p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>{t("staff")}</TableHead>
                  <TableHead>{t("rcpt_checkin")}</TableHead>
                  <TableHead>{t("rcpt_checkout")}</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {shifts.map((s) => (
                  <TableRow key={s.id}>
                    <TableCell>
                      <div className="font-medium">{s.staff_name}</div>
                      {s.reason && (
                        <div className="text-xs text-muted-foreground">{s.reason}</div>
                      )}
                    </TableCell>
                    <TableCell className="text-xs text-muted-foreground">{hm(s.clock_in)}</TableCell>
                    <TableCell className="text-xs">
                      {s.clock_out ? (
                        <span className="text-muted-foreground">{hm(s.clock_out)}</span>
                      ) : (
                        <Badge variant="success">{t("on_shift")}</Badge>
                      )}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </Card>

        {/* Warnings */}
        <Card className="overflow-hidden p-0">
          <div className="flex items-center gap-2 border-b border-border p-4 text-sm font-medium">
            <AlertTriangle className="h-4 w-4 text-rose-500" />
            {t("warnings_log")}
          </div>
          {warnings.length === 0 ? (
            <p className="p-6 text-center text-sm text-muted-foreground">{t("no_warnings")}</p>
          ) : (
            <div className="divide-y divide-border">
              {warnings.map((w) => (
                <div key={w.id} className="p-3 text-sm">
                  <div className="flex items-center justify-between">
                    <span className="font-medium">{w.staff_name}</span>
                    <span className="text-xs text-muted-foreground">{hm(w.at)}</span>
                  </div>
                  <p className="mt-0.5 text-muted-foreground">{w.message}</p>
                  <p className="mt-0.5 text-xs text-[hsl(var(--champagne))]">— {w.issued_by_name}</p>
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>

      <Dialog open={target !== null} onOpenChange={(o) => !o && setTarget(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>
              {t("issue_warning")} · {target?.name}
            </DialogTitle>
          </DialogHeader>
          <form onSubmit={submitWarning} className="space-y-4">
            <div>
              <Label>{t("warning_message")}</Label>
              <Input value={message} onChange={(e) => setMessage(e.target.value)} required />
            </div>
            <Button type="submit" variant="destructive" disabled={busy} className="w-full">
              <AlertTriangle />
              {t("issue_warning")}
            </Button>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
