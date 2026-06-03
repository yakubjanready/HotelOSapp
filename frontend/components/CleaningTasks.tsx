"use client";

import { useRef, useState } from "react";
import { Sparkles, Play, Camera, Clock, AlertTriangle, User } from "lucide-react";
import { api } from "@/lib/api";
import { GATEWAY } from "@/lib/config";
import { useI18n } from "@/lib/i18n";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { EmptyState } from "@/components/ui/empty-state";

export type CleaningTask = {
  task_id: string;
  room_no: number;
  status: string;
  assigned_to: string | null;
  assigned_to_name: string | null;
  started_at: string | null;
  deadline: string | null;
  completed_at: string | null;
  photo_media_id: string | null;
  overdue: boolean;
};

type Props = {
  tasks: CleaningTask[];
  // "mine": only the caller's tasks. "queue": every room to clean, any can claim.
  // "all": read-only overview (supervisor/admin).
  mode: "mine" | "queue" | "all";
  myId: string;
  token: string | null;
  notify: (text: string, kind?: "ok" | "err") => void;
};

function isOverdue(t: CleaningTask) {
  return t.status === "cleaning" && t.deadline != null && Date.now() > new Date(t.deadline).getTime();
}

export default function CleaningTasks({ tasks, mode, myId, token, notify }: Props) {
  const { t } = useI18n();
  const fileRef = useRef<HTMLInputElement>(null);
  const pendingTask = useRef<string | null>(null);
  const [working, setWorking] = useState<string | null>(null);

  const visible = mode === "mine" ? tasks.filter((x) => x.assigned_to === myId) : tasks;
  const canAct = mode === "mine" || mode === "queue";

  async function start(taskId: string) {
    setWorking(taskId);
    const res = await api(`/housekeeping/tasks/${taskId}/start`, { method: "POST", token, body: {} });
    setWorking(null);
    if (!res.ok) notify(res.data?.error || `Error ${res.status}`, "err");
  }

  function choosePhoto(taskId: string) {
    pendingTask.current = taskId;
    fileRef.current?.click();
  }

  async function onPhoto(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = ""; // allow re-selecting the same file
    const taskId = pendingTask.current;
    if (!file || !taskId) return;
    setWorking(taskId);
    try {
      // 1) upload the mandatory photo to the immutable media store
      const form = new FormData();
      form.append("file", file);
      form.append("kind", "housekeeping");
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
      // 2) complete the task with the photo's media id
      const res = await api(`/housekeeping/tasks/${taskId}/complete`, {
        method: "POST",
        token,
        body: { photo_media_id: upData.media_id },
      });
      if (!res.ok) notify(res.data?.error || `Error ${res.status}`, "err");
    } catch {
      notify("Upload failed", "err");
    } finally {
      setWorking(null);
      pendingTask.current = null;
    }
  }

  if (visible.length === 0) {
    return <EmptyState icon={Sparkles} title={mode === "mine" ? t("no_my_tasks") : t("no_tasks")} />;
  }

  return (
    <>
      <input ref={fileRef} type="file" accept="image/*" capture="environment" hidden onChange={onPhoto} />
      <div className="grid gap-2 md:grid-cols-2">
        {visible.map((task) => {
          const overdue = isOverdue(task);
          const busy = working === task.task_id;
          return (
            <Card key={task.task_id} className="flex items-center gap-3 p-3 text-sm">
              <span className="rounded bg-muted px-2 py-0.5 font-mono text-xs">#{task.room_no}</span>
              <div className="flex-1">
                <div className="flex items-center gap-2">
                  <Badge variant={task.status === "cleaning" ? "warning" : "info"}>
                    {task.status}
                  </Badge>
                  {overdue && (
                    <Badge variant="danger" className="gap-1">
                      <AlertTriangle className="h-3 w-3" /> {t("overdue")}
                    </Badge>
                  )}
                </div>
                <div className="mt-1 flex items-center gap-2 text-xs text-muted-foreground">
                  {mode !== "mine" && task.assigned_to_name && (
                    <span className="inline-flex items-center gap-1">
                      <User className="h-3 w-3" />
                      {task.assigned_to === myId ? t("me") : task.assigned_to_name}
                    </span>
                  )}
                  {task.deadline && (
                    <span className="inline-flex items-center gap-1">
                      <Clock className="h-3 w-3" />
                      {new Date(task.deadline).toLocaleTimeString([], {
                        hour: "2-digit",
                        minute: "2-digit",
                      })}
                    </span>
                  )}
                </div>
              </div>

              {canAct && task.status === "assigned" && (
                <Button size="sm" disabled={busy} onClick={() => start(task.task_id)}>
                  <Play />
                  {t("start_cleaning")}
                </Button>
              )}
              {canAct && task.status === "cleaning" && task.assigned_to === myId && (
                <Button size="sm" disabled={busy} onClick={() => choosePhoto(task.task_id)}>
                  <Camera />
                  {busy ? "…" : t("finish_photo")}
                </Button>
              )}
            </Card>
          );
        })}
      </div>
    </>
  );
}
