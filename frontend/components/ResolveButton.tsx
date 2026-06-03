"use client";

import { useRef, useState } from "react";
import { Wrench, Camera } from "lucide-react";
import { api } from "@/lib/api";
import { GATEWAY } from "@/lib/config";
import { useAuth } from "@/lib/auth";
import { useToast } from "@/lib/toast";
import { useI18n } from "@/lib/i18n";
import { Button } from "@/components/ui/button";

// Resolve a maintenance issue, uploading a mandatory completion photo first.
export default function ResolveButton({ issueId }: { issueId: string }) {
  const { token } = useAuth();
  const { notify } = useToast();
  const { t } = useI18n();
  const fileRef = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);

  async function onPhoto(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    setBusy(true);
    try {
      const form = new FormData();
      form.append("file", file);
      form.append("kind", "maintenance");
      const up = await fetch(`${GATEWAY}/media`, {
        method: "POST",
        headers: token ? { Authorization: `Bearer ${token}` } : {},
        body: form,
      });
      const upData = await up.json();
      if (!up.ok) {
        notify(upData?.error || "Upload failed", "err");
        return;
      }
      const res = await api(`/maintenance/resolve/${issueId}`, {
        method: "POST",
        token,
        body: { photo_media_id: upData.media_id },
      });
      if (res.ok) notify(t("act_resolve"), "ok");
      else notify(res.data?.error || `Error ${res.status}`, "err");
    } catch {
      notify("Upload failed", "err");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <input ref={fileRef} type="file" accept="image/*" capture="environment" hidden onChange={onPhoto} />
      <Button variant="secondary" size="sm" disabled={busy} onClick={() => fileRef.current?.click()}>
        {busy ? <Wrench className="animate-pulse" /> : <Camera />}
        {busy ? "…" : t("act_resolve")}
      </Button>
    </>
  );
}
