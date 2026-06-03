"use client";

import {
  ResponsiveContainer,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  PieChart,
  Pie,
  Cell,
  BarChart,
  Bar,
  Legend,
} from "recharts";
import { useI18n } from "@/lib/i18n";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

const CHAMPAGNE = "#C8A96A";
const EMERALD = "#10b981";
const BLUE = "#3b82f6";
const AMBER = "#f59e0b";
const ZINC = "#9aa0ad";
const GRID = "#9aa0ad33";

type Flow = { date: string; arrivals: number; departures: number };
type Summary = Record<string, number>;

export default function ReportsCharts({ flow, summary }: { flow: Flow[]; summary: Summary }) {
  const { t } = useI18n();

  const occupied = summary.occupied ?? 0;
  const available = summary.available ?? 0;
  const cleaning = summary.dirty_or_cleaning ?? 0;
  const total = summary.total_rooms ?? 0;
  const other = Math.max(0, total - occupied - available - cleaning);
  const statusData = [
    { name: t("occupied"), value: occupied, color: BLUE },
    { name: t("available"), value: available, color: EMERALD },
    { name: t("cleaning"), value: cleaning, color: AMBER },
    ...(other > 0 ? [{ name: "—", value: other, color: ZINC }] : []),
  ].filter((d) => d.value > 0);

  const rateData = [
    { name: t("kpi_adr"), value: Math.round(summary.adr ?? 0) },
    { name: t("kpi_revpar"), value: Math.round(summary.revpar ?? 0) },
  ];

  const shortDate = (d: string) => d.slice(5);

  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card className="lg:col-span-2">
        <CardHeader>
          <CardTitle className="text-base">{t("flow_title")}</CardTitle>
        </CardHeader>
        <CardContent className="h-64">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={flow} margin={{ left: -20, right: 8, top: 4 }}>
              <defs>
                <linearGradient id="arr" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor={EMERALD} stopOpacity={0.5} />
                  <stop offset="100%" stopColor={EMERALD} stopOpacity={0} />
                </linearGradient>
                <linearGradient id="dep" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor={BLUE} stopOpacity={0.5} />
                  <stop offset="100%" stopColor={BLUE} stopOpacity={0} />
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" stroke={GRID} />
              <XAxis dataKey="date" tickFormatter={shortDate} tick={{ fontSize: 11, fill: ZINC }} />
              <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: ZINC }} />
              <Tooltip />
              <Legend />
              <Area type="monotone" dataKey="arrivals" name={t("arrivals")} stroke={EMERALD} fill="url(#arr)" strokeWidth={2} />
              <Area type="monotone" dataKey="departures" name={t("departures")} stroke={BLUE} fill="url(#dep)" strokeWidth={2} />
            </AreaChart>
          </ResponsiveContainer>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">{t("kpi_occupancy")}</CardTitle>
        </CardHeader>
        <CardContent className="h-56">
          <ResponsiveContainer width="100%" height="100%">
            <PieChart>
              <Pie data={statusData} dataKey="value" nameKey="name" innerRadius={48} outerRadius={78} paddingAngle={2}>
                {statusData.map((d, i) => (
                  <Cell key={i} fill={d.color} stroke="transparent" />
                ))}
              </Pie>
              <Tooltip />
              <Legend />
            </PieChart>
          </ResponsiveContainer>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">ADR · RevPAR</CardTitle>
        </CardHeader>
        <CardContent className="h-56">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={rateData} margin={{ left: -20, right: 8, top: 4 }}>
              <CartesianGrid strokeDasharray="3 3" stroke={GRID} vertical={false} />
              <XAxis dataKey="name" tick={{ fontSize: 11, fill: ZINC }} />
              <YAxis tick={{ fontSize: 11, fill: ZINC }} />
              <Tooltip />
              <Bar dataKey="value" name="$" fill={CHAMPAGNE} radius={[6, 6, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </CardContent>
      </Card>
    </div>
  );
}
