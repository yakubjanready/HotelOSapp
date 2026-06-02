"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/lib/auth";
import { useI18n } from "@/lib/i18n";
import LangSwitcher from "@/components/LangSwitcher";

const DEMO = [
  ["superadmin@hotelos.dev", "Admin!2026", "Super Admin"],
  ["reception@hotelos.dev", "Reception!2026", "Receptionist"],
  ["cleaner@hotelos.dev", "Cleaner!2026", "Housekeeper"],
];

export default function LoginPage() {
  const { login, user, ready } = useAuth();
  const { t } = useI18n();
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (ready && user) router.replace("/dashboard");
  }, [ready, user, router]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      await login(email.trim(), password);
      router.replace("/dashboard");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="min-h-screen flex items-center justify-center p-6">
      <div className="w-full max-w-md">
        <div className="flex justify-between items-center mb-6">
          <div className="flex items-center gap-3">
            <span className="text-3xl">🏨</span>
            <div>
              <h1 className="font-display text-2xl text-champagne leading-none">{t("app_title")}</h1>
              <p className="text-xs text-muted mt-1">{t("subtitle")}</p>
            </div>
          </div>
          <LangSwitcher />
        </div>

        <form onSubmit={submit} className="card p-7 space-y-4">
          <div>
            <label className="block text-xs text-muted mb-1">{t("email")}</label>
            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
              className="w-full rounded-xl bg-onyx border border-white/10 px-3 py-2.5 outline-none focus:border-champagne"
            />
          </div>
          <div>
            <label className="block text-xs text-muted mb-1">{t("password")}</label>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              className="w-full rounded-xl bg-onyx border border-white/10 px-3 py-2.5 outline-none focus:border-champagne"
            />
          </div>
          {error && <p className="text-sm text-rose-400">{error}</p>}
          <button
            type="submit"
            disabled={busy}
            className="w-full rounded-xl bg-champagne text-onyx font-semibold py-2.5 hover:brightness-110 disabled:opacity-60"
          >
            {busy ? t("signing_in") : t("sign_in")}
          </button>
        </form>

        <div className="mt-5 text-xs text-muted">
          <p className="mb-2 uppercase tracking-wide">Demo accounts</p>
          <div className="space-y-1">
            {DEMO.map(([e, p, label]) => (
              <button
                key={e}
                onClick={() => {
                  setEmail(e);
                  setPassword(p);
                }}
                className="block w-full text-left rounded-lg bg-white/5 px-3 py-2 hover:bg-white/10"
              >
                <span className="text-ivory">{label}</span> — {e} / {p}
              </button>
            ))}
          </div>
        </div>
      </div>
    </main>
  );
}
