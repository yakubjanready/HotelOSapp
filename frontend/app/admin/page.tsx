"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/lib/auth";
import { useI18n } from "@/lib/i18n";
import { api } from "@/lib/api";
import LangSwitcher from "@/components/LangSwitcher";

type Summary = Record<string, number>;
type AuditRow = { user_id: string; role: string; action: string; path: string; status: number; at: string };

export default function AdminPage() {
  const { user, token, ready, can } = useAuth();
  const { t } = useI18n();
  const router = useRouter();
  const [summary, setSummary] = useState<Summary | null>(null);
  const [audit, setAudit] = useState<AuditRow[]>([]);
  const [settings, setSettings] = useState<Record<string, string>>({});

  const canReports = can("reports:view");
  const canAudit = can("audit:view");
  const canSettings = can("settings:view");

  useEffect(() => {
    if (ready && !user) router.replace("/");
    if (ready && user && !(canReports || canAudit || canSettings)) router.replace("/dashboard");
  }, [ready, user, canReports, canAudit, canSettings, router]);

  useEffect(() => {
    if (!token) return;
    if (canReports) api("/reports/summary", { token }).then((r) => r.ok && setSummary(r.data.summary));
    if (canAudit) api("/audit", { token }).then((r) => r.ok && setAudit(r.data.audit));
    if (canSettings) api("/settings", { token }).then((r) => r.ok && setSettings(r.data.settings));
  }, [token, canReports, canAudit, canSettings]);

  if (!user) return null;

  const kpis: [string, string][] = summary
    ? [
        [t("kpi_occupancy"), `${Math.round((summary.occupancy_rate ?? 0) * 100)}%`],
        [t("kpi_adr"), `$${(summary.adr ?? 0).toFixed(2)}`],
        [t("kpi_revpar"), `$${(summary.revpar ?? 0).toFixed(2)}`],
        [t("kpi_revenue"), `$${(summary.revenue ?? 0).toFixed(2)}`],
        [t("occupied"), `${summary.occupied}/${summary.total_rooms}`],
        [t("open_issues"), `${summary.open_issues}`],
      ]
    : [];

  return (
    <main className="min-h-screen">
      <header className="sticky top-0 z-10 flex items-center justify-between px-6 py-4 bg-panel/80 backdrop-blur border-b border-white/10">
        <div className="flex items-center gap-3">
          <button onClick={() => router.replace("/dashboard")} className="text-sm text-muted hover:text-ivory">
            {t("back")}
          </button>
          <h1 className="font-display text-xl text-champagne">{t("admin")}</h1>
        </div>
        <div className="flex items-center gap-3">
          <span className="text-[11px] text-champagne">{user.role_label}</span>
          <LangSwitcher />
        </div>
      </header>

      <div className="p-6 max-w-6xl mx-auto space-y-7">
        {canReports && summary && (
          <section>
            <h2 className="text-sm text-muted border-b border-white/10 pb-2 mb-3">{t("rooms")}</h2>
            <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
              {kpis.map(([label, value]) => (
                <div key={label} className="card p-4 border-t-4 border-t-champagne">
                  <div className="text-2xl font-bold">{value}</div>
                  <div className="text-xs text-muted mt-1">{label}</div>
                </div>
              ))}
            </div>
          </section>
        )}

        {canSettings && (
          <section>
            <h2 className="text-sm text-muted border-b border-white/10 pb-2 mb-3">{t("settings_title")}</h2>
            <div className="card p-4 grid sm:grid-cols-2 gap-2 text-sm">
              {Object.entries(settings).map(([k, v]) => (
                <div key={k} className="flex justify-between gap-3">
                  <span className="text-muted">{k}</span>
                  <span className="font-mono">{v}</span>
                </div>
              ))}
            </div>
          </section>
        )}

        {canAudit && (
          <section>
            <h2 className="text-sm text-muted border-b border-white/10 pb-2 mb-3">{t("audit_log")}</h2>
            <div className="card overflow-hidden">
              <table className="w-full text-xs">
                <thead className="text-muted bg-white/5">
                  <tr>
                    <th className="text-left px-3 py-2">role</th>
                    <th className="text-left px-3 py-2">action</th>
                    <th className="text-left px-3 py-2">path</th>
                    <th className="text-left px-3 py-2">status</th>
                    <th className="text-left px-3 py-2">at</th>
                  </tr>
                </thead>
                <tbody>
                  {audit.map((row, i) => (
                    <tr key={i} className="border-t border-white/5">
                      <td className="px-3 py-1.5 text-champagne">{row.role}</td>
                      <td className="px-3 py-1.5 font-mono">{row.action}</td>
                      <td className="px-3 py-1.5 font-mono text-muted">{row.path}</td>
                      <td className="px-3 py-1.5">{row.status}</td>
                      <td className="px-3 py-1.5 text-muted">{row.at.slice(11, 19)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        )}
      </div>
    </main>
  );
}
