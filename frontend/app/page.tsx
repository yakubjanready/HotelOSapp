"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { motion } from "framer-motion";
import {
  LogIn,
  AlertCircle,
  ShieldCheck,
  Gauge,
  ConciergeBell,
  ClipboardList,
  Sparkles,
  UtensilsCrossed,
  Hammer,
  Wrench,
  BellRing,
  User,
} from "lucide-react";
import { useAuth } from "@/lib/auth";
import { useI18n } from "@/lib/i18n";
import LangSwitcher from "@/components/LangSwitcher";
import { ThemeToggle } from "@/components/theme-toggle";
import { Brand } from "@/components/brand";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input, Label } from "@/components/ui/input";

// One test account per role — click to sign in instantly and try each panel.
const DEMO: [string, string, string, typeof ShieldCheck][] = [
  ["superadmin@hotelos.dev", "Admin!2026", "Super Admin", ShieldCheck],
  ["manager@hotelos.dev", "Manager!2026", "Manager", Gauge],
  ["reception@hotelos.dev", "Reception!2026", "Receptionist", ConciergeBell],
  ["housekeeping@hotelos.dev", "House!2026", "Housekeeping Lead", ClipboardList],
  ["cleaner@hotelos.dev", "Cleaner!2026", "Housekeeper", Sparkles],
  ["roomservice@hotelos.dev", "Service!2026", "Room Service", UtensilsCrossed],
  ["maintenance@hotelos.dev", "Maint!2026", "Maintenance Lead", Hammer],
  ["technician@hotelos.dev", "Tech!2026", "Technician", Wrench],
  ["concierge@hotelos.dev", "Concierge!2026", "Concierge", BellRing],
  ["guest@hotelos.dev", "Guest!2026", "Guest", User],
];

export default function LoginPage() {
  const { login, user, ready } = useAuth();
  const { t } = useI18n();
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  // Guests land on their own portal; staff on the operations console.
  const destFor = (role: string) => (role === "guest" ? "/guest" : "/dashboard");

  useEffect(() => {
    if (ready && user) router.replace(destFor(user.role));
  }, [ready, user, router]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      await login(email.trim(), password);
      // Redirect is handled by the effect once the user state updates.
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed");
    } finally {
      setBusy(false);
    }
  }

  async function quickLogin(demoEmail: string, demoPassword: string) {
    setEmail(demoEmail);
    setPassword(demoPassword);
    setError("");
    setBusy(true);
    try {
      await login(demoEmail, demoPassword);
      // The effect redirects once the user state updates.
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center p-6">
      <motion.div
        initial={{ opacity: 0, y: 14 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.4, ease: [0.22, 1, 0.36, 1] }}
        className="w-full max-w-md"
      >
        <div className="mb-6 flex items-center justify-between">
          <Brand size="lg" />
          <div className="flex items-center gap-2">
            <ThemeToggle />
            <LangSwitcher />
          </div>
        </div>

        <Card>
          <CardContent className="p-7">
            <form onSubmit={submit} className="space-y-4">
              <div>
                <Label htmlFor="email">{t("email")}</Label>
                <Input
                  id="email"
                  type="email"
                  autoComplete="username"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  required
                />
              </div>
              <div>
                <Label htmlFor="password">{t("password")}</Label>
                <Input
                  id="password"
                  type="password"
                  autoComplete="current-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                />
              </div>
              {error && (
                <p className="flex items-center gap-1.5 text-sm text-rose-500 dark:text-rose-400">
                  <AlertCircle className="h-4 w-4" /> {error}
                </p>
              )}
              <Button type="submit" disabled={busy} className="w-full">
                <LogIn />
                {busy ? t("signing_in") : t("sign_in")}
              </Button>
            </form>
          </CardContent>
        </Card>

        <div className="mt-5 text-xs text-muted-foreground">
          <p className="mb-2 uppercase tracking-wide">Test accounts — click to sign in</p>
          <div className="grid grid-cols-2 gap-2">
            {DEMO.map(([e, p, label, Icon]) => (
              <button
                key={e}
                type="button"
                disabled={busy}
                onClick={() => quickLogin(e, p)}
                title={`${e} / ${p}`}
                className="flex items-center gap-2 rounded-lg border border-border bg-card/60 px-3 py-2 text-left transition-colors hover:bg-accent disabled:opacity-60"
              >
                <Icon className="h-4 w-4 shrink-0 text-[hsl(var(--champagne))]" />
                <span className="truncate text-foreground">{label}</span>
              </button>
            ))}
          </div>
        </div>
      </motion.div>
    </main>
  );
}
