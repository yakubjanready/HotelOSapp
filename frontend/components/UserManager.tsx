"use client";

import { useCallback, useEffect, useState } from "react";
import { UserPlus, Pencil, Ban, CheckCircle2, ShieldCheck } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useToast } from "@/lib/toast";
import { useI18n } from "@/lib/i18n";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input, Label } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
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
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";

type ManagedUser = {
  id: string;
  email: string;
  full_name: string;
  role: string;
  role_label: string;
  is_active: boolean;
};
type RoleOption = { name: string; label: string };

type Draft = {
  id?: string;
  email: string;
  full_name: string;
  role: string;
  password: string;
};

const EMPTY: Draft = { email: "", full_name: "", role: "", password: "" };

export default function UserManager() {
  const { token, can } = useAuth();
  const { notify } = useToast();
  const { t } = useI18n();
  const [users, setUsers] = useState<ManagedUser[] | null>(null);
  const [roles, setRoles] = useState<RoleOption[]>([]);
  const [open, setOpen] = useState(false);
  const [mode, setMode] = useState<"create" | "edit">("create");
  const [draft, setDraft] = useState<Draft>(EMPTY);
  const [busy, setBusy] = useState(false);

  const canCreate = can("users:create");
  const canUpdate = can("users:update");

  const load = useCallback(async () => {
    const res = await api("/users", { token });
    if (res.ok) setUsers(res.data.users);
    else notify(res.data?.error || `Error ${res.status}`, "err");
  }, [token, notify]);

  useEffect(() => {
    load();
    api("/roles", { token }).then((r) => r.ok && setRoles(r.data.roles));
  }, [load, token]);

  function openCreate() {
    setMode("create");
    setDraft({ ...EMPTY, role: roles[0]?.name ?? "" });
    setOpen(true);
  }

  function openEdit(u: ManagedUser) {
    setMode("edit");
    setDraft({ id: u.id, email: u.email, full_name: u.full_name, role: u.role, password: "" });
    setOpen(true);
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    let res;
    if (mode === "create") {
      res = await api("/users", {
        method: "POST",
        token,
        body: {
          email: draft.email,
          full_name: draft.full_name,
          password: draft.password,
          role: draft.role,
        },
      });
    } else {
      res = await api(`/users/${draft.id}`, {
        method: "PATCH",
        token,
        body: {
          full_name: draft.full_name,
          role: draft.role,
          ...(draft.password ? { password: draft.password } : {}),
        },
      });
    }
    setBusy(false);
    if (res.ok) {
      notify(mode === "create" ? t("user_created") : t("user_saved"), "ok");
      setOpen(false);
      load();
    } else {
      notify(res.data?.error || `Error ${res.status}`, "err");
    }
  }

  async function toggleActive(u: ManagedUser) {
    const res = await api(`/users/${u.id}/${u.is_active ? "block" : "activate"}`, {
      method: "POST",
      token,
      body: {},
    });
    if (res.ok) load();
    else notify(res.data?.error || `Error ${res.status}`, "err");
  }

  return (
    <Card className="overflow-hidden p-0">
      <div className="flex items-center justify-between gap-3 border-b border-border p-4">
        <div className="flex items-center gap-2 text-sm font-medium">
          <ShieldCheck className="h-4 w-4 text-[hsl(var(--champagne))]" />
          {t("users")}
        </div>
        {canCreate && (
          <Button size="sm" onClick={openCreate}>
            <UserPlus />
            {t("add_user")}
          </Button>
        )}
      </div>

      {!users ? (
        <div className="space-y-2 p-4">
          {Array.from({ length: 5 }).map((_, i) => (
            <Skeleton key={i} className="h-9 w-full" />
          ))}
        </div>
      ) : users.length === 0 ? (
        <p className="p-6 text-center text-sm text-muted-foreground">{t("no_users")}</p>
      ) : (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>{t("full_name")}</TableHead>
              <TableHead>{t("email")}</TableHead>
              <TableHead>{t("role")}</TableHead>
              <TableHead>{t("status")}</TableHead>
              <TableHead className="text-right">{t("actions")}</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {users.map((u) => (
              <TableRow key={u.id}>
                <TableCell className="font-medium">{u.full_name}</TableCell>
                <TableCell className="font-mono text-xs text-muted-foreground">{u.email}</TableCell>
                <TableCell>
                  <Badge variant="primary">{u.role_label}</Badge>
                </TableCell>
                <TableCell>
                  <Badge variant={u.is_active ? "success" : "danger"}>
                    {u.is_active ? t("active") : t("blocked")}
                  </Badge>
                </TableCell>
                <TableCell>
                  <div className="flex justify-end gap-1.5">
                    {canUpdate && (
                      <Button variant="outline" size="sm" onClick={() => openEdit(u)}>
                        <Pencil />
                        {t("edit")}
                      </Button>
                    )}
                    {canUpdate && (
                      <Button
                        variant={u.is_active ? "destructive" : "secondary"}
                        size="sm"
                        onClick={() => toggleActive(u)}
                      >
                        {u.is_active ? <Ban /> : <CheckCircle2 />}
                        {u.is_active ? t("block") : t("activate")}
                      </Button>
                    )}
                  </div>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{mode === "create" ? t("add_user") : t("edit_user")}</DialogTitle>
          </DialogHeader>
          <form onSubmit={submit} className="space-y-4">
            {mode === "create" && (
              <div>
                <Label htmlFor="u-email">{t("email")}</Label>
                <Input
                  id="u-email"
                  type="email"
                  value={draft.email}
                  onChange={(e) => setDraft({ ...draft, email: e.target.value })}
                  required
                />
              </div>
            )}
            <div>
              <Label htmlFor="u-name">{t("full_name")}</Label>
              <Input
                id="u-name"
                value={draft.full_name}
                onChange={(e) => setDraft({ ...draft, full_name: e.target.value })}
                required
              />
            </div>
            <div>
              <Label>{t("role")}</Label>
              <Select value={draft.role} onValueChange={(v) => setDraft({ ...draft, role: v })}>
                <SelectTrigger>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {roles.map((r) => (
                    <SelectItem key={r.name} value={r.name}>
                      {r.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div>
              <Label htmlFor="u-pwd">
                {mode === "create" ? t("password") : t("pwd_reset_opt")}
              </Label>
              <Input
                id="u-pwd"
                type="password"
                value={draft.password}
                onChange={(e) => setDraft({ ...draft, password: e.target.value })}
                required={mode === "create"}
                minLength={8}
                autoComplete="new-password"
              />
            </div>
            <Button type="submit" disabled={busy} className="w-full">
              {mode === "create" ? t("create") : t("save")}
            </Button>
          </form>
        </DialogContent>
      </Dialog>
    </Card>
  );
}
