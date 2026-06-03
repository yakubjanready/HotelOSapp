"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  ArrowLeft,
  Percent,
  DollarSign,
  TrendingUp,
  Wallet,
  BedDouble,
  Wrench,
  Settings2,
  ScrollText,
  BarChart3,
  UsersRound,
  Activity as ActivityIcon,
  Trophy,
  Contact,
  BedDouble as BedIcon,
  CalendarCheck,
  IdCard,
  type LucideIcon,
} from "lucide-react";
import { useAuth } from "@/lib/auth";
import { useI18n } from "@/lib/i18n";
import { api } from "@/lib/api";
import LangSwitcher from "@/components/LangSwitcher";
import { ThemeToggle } from "@/components/theme-toggle";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Stagger, StaggerItem, CountUp } from "@/components/ui/motion";
import UserManager from "@/components/UserManager";
import StaffActivityBoard from "@/components/StaffActivityBoard";
import TeamPanel from "@/components/TeamPanel";
import ReportsCharts from "@/components/ReportsCharts";
import { StaffList, GuestList, RoomList, BookingList } from "@/components/ConsoleLists";
import { cn } from "@/lib/utils";

type Summary = Record<string, number>;
type AuditRow = {
  user_id: string;
  role: string;
  action: string;
  path: string;
  status: number;
  at: string;
};

type Kpi = { label: string; value: number; format: (n: number) => string; icon: LucideIcon };

export default function AdminPage() {
  const { user, token, ready, can } = useAuth();
  const { t } = useI18n();
  const router = useRouter();
  const [summary, setSummary] = useState<Summary | null>(null);
  const [flow, setFlow] = useState<{ date: string; arrivals: number; departures: number }[]>([]);
  const [audit, setAudit] = useState<AuditRow[]>([]);
  const [settings, setSettings] = useState<Record<string, string>>({});

  const canReports = can("reports:view");
  const canAudit = can("audit:view");
  const canSettings = can("settings:view");
  const canUsers = can("users:view");
  const canTeam = can("attendance:view");
  const canOps = can("frontdesk:view");

  useEffect(() => {
    // Console access is for managers/admins; canOps only gates the ops tabs inside.
    if (ready && !user) router.replace("/");
    if (ready && user && !(canReports || canAudit || canSettings || canUsers || canTeam))
      router.replace("/dashboard");
  }, [ready, user, canReports, canAudit, canSettings, canUsers, canTeam, router]);

  useEffect(() => {
    if (!token) return;
    if (canReports) {
      api("/reports/summary", { token }).then((r) => r.ok && setSummary(r.data.summary));
      api("/reports/stats?days=7", { token }).then((r) => r.ok && setFlow(r.data.stats.series));
    }
    if (canAudit) api("/audit", { token }).then((r) => r.ok && setAudit(r.data.audit));
    if (canSettings) api("/settings", { token }).then((r) => r.ok && setSettings(r.data.settings));
  }, [token, canReports, canAudit, canSettings]);

  if (!user) return null;

  const kpis: Kpi[] = summary
    ? [
        { label: t("kpi_occupancy"), value: (summary.occupancy_rate ?? 0) * 100, format: (n) => `${Math.round(n)}%`, icon: Percent },
        { label: t("kpi_adr"), value: summary.adr ?? 0, format: (n) => `$${n.toFixed(0)}`, icon: DollarSign },
        { label: t("kpi_revpar"), value: summary.revpar ?? 0, format: (n) => `$${n.toFixed(0)}`, icon: TrendingUp },
        { label: t("kpi_revenue"), value: summary.revenue ?? 0, format: (n) => `$${Math.round(n).toLocaleString()}`, icon: Wallet },
        { label: t("occupied"), value: summary.occupied ?? 0, format: (n) => `${Math.round(n)}/${summary.total_rooms ?? 0}`, icon: BedDouble },
        { label: t("open_issues"), value: summary.open_issues ?? 0, format: (n) => `${Math.round(n)}`, icon: Wrench },
      ]
    : [];

  const tabs = [
    canReports && { value: "reports", label: t("rooms"), icon: BarChart3 },
    canReports && { value: "activity", label: t("activity"), icon: ActivityIcon },
    canTeam && { value: "team", label: t("team"), icon: Trophy },
    canTeam && { value: "staff", label: t("staff_list"), icon: IdCard },
    canOps && { value: "guests", label: t("guests_list"), icon: Contact },
    canOps && { value: "rooms", label: t("rooms"), icon: BedIcon },
    canOps && { value: "bookings", label: t("bookings"), icon: CalendarCheck },
    canUsers && { value: "users", label: t("users"), icon: UsersRound },
    canSettings && { value: "settings", label: t("settings_title"), icon: Settings2 },
    canAudit && { value: "audit", label: t("audit_log"), icon: ScrollText },
  ].filter(Boolean) as { value: string; label: string; icon: LucideIcon }[];

  return (
    <main className="min-h-screen">
      <header className="sticky top-0 z-20 flex items-center justify-between border-b border-border bg-background/80 px-6 py-3.5 backdrop-blur">
        <div className="flex items-center gap-3">
          <Button variant="ghost" size="sm" onClick={() => router.replace("/dashboard")}>
            <ArrowLeft />
            {t("admin")}
          </Button>
        </div>
        <div className="flex items-center gap-3">
          <span className="text-[11px] text-[hsl(var(--champagne))]">{user.role_label}</span>
          <ThemeToggle />
          <LangSwitcher />
        </div>
      </header>

      <div className="mx-auto max-w-6xl space-y-6 p-6">
        {tabs.length > 0 && (
          <Tabs defaultValue={tabs[0].value}>
            <TabsList className="flex h-auto flex-wrap justify-start gap-1">
              {tabs.map((tab) => (
                <TabsTrigger key={tab.value} value={tab.value}>
                  <tab.icon />
                  {tab.label}
                </TabsTrigger>
              ))}
            </TabsList>

            {canReports && (
              <TabsContent value="reports">
                {!summary ? (
                  <div className="grid grid-cols-2 gap-3 md:grid-cols-3 lg:grid-cols-6">
                    {Array.from({ length: 6 }).map((_, i) => (
                      <Skeleton key={i} className="h-[88px] w-full" />
                    ))}
                  </div>
                ) : (
                  <Stagger className="grid grid-cols-2 gap-3 md:grid-cols-3 lg:grid-cols-6">
                    {kpis.map((k) => (
                      <StaggerItem key={k.label}>
                        <Card className="border-t-2 border-t-[hsl(var(--champagne))] p-4">
                          <div className="flex items-center justify-between">
                            <CountUp
                              value={k.value}
                              format={k.format}
                              className="text-2xl font-bold"
                            />
                            <k.icon className="h-5 w-5 text-[hsl(var(--champagne))]" />
                          </div>
                          <div className="mt-1 text-xs text-muted-foreground">{k.label}</div>
                        </Card>
                      </StaggerItem>
                    ))}
                  </Stagger>
                )}

                {summary && flow.length > 0 && (
                  <div className="mt-4">
                    <ReportsCharts flow={flow} summary={summary} />
                  </div>
                )}
              </TabsContent>
            )}

            {canReports && (
              <TabsContent value="activity">
                <StaffActivityBoard />
              </TabsContent>
            )}

            {canTeam && (
              <TabsContent value="team">
                <TeamPanel />
              </TabsContent>
            )}

            {canTeam && (
              <TabsContent value="staff">
                <StaffList />
              </TabsContent>
            )}

            {canOps && (
              <TabsContent value="guests">
                <GuestList />
              </TabsContent>
            )}

            {canOps && (
              <TabsContent value="rooms">
                <RoomList />
              </TabsContent>
            )}

            {canOps && (
              <TabsContent value="bookings">
                <BookingList />
              </TabsContent>
            )}

            {canUsers && (
              <TabsContent value="users">
                <UserManager />
              </TabsContent>
            )}

            {canSettings && (
              <TabsContent value="settings">
                <Card className="grid gap-2 p-4 text-sm sm:grid-cols-2">
                  {Object.entries(settings).map(([k, v]) => (
                    <div key={k} className="flex justify-between gap-3 border-b border-border/50 py-1.5">
                      <span className="text-muted-foreground">{k}</span>
                      <span className="font-mono">{v}</span>
                    </div>
                  ))}
                </Card>
              </TabsContent>
            )}

            {canAudit && (
              <TabsContent value="audit">
                <Card className="overflow-hidden p-0">
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>role</TableHead>
                        <TableHead>action</TableHead>
                        <TableHead>path</TableHead>
                        <TableHead>status</TableHead>
                        <TableHead>at</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {audit.map((row, i) => (
                        <TableRow key={i}>
                          <TableCell className="text-[hsl(var(--champagne))]">{row.role}</TableCell>
                          <TableCell className="font-mono text-xs">{row.action}</TableCell>
                          <TableCell className="font-mono text-xs text-muted-foreground">
                            {row.path}
                          </TableCell>
                          <TableCell>
                            <Badge
                              variant={row.status < 400 ? "success" : "danger"}
                              className={cn("font-mono")}
                            >
                              {row.status}
                            </Badge>
                          </TableCell>
                          <TableCell className="text-muted-foreground">{row.at.slice(11, 19)}</TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </Card>
              </TabsContent>
            )}
          </Tabs>
        )}
      </div>
    </main>
  );
}
