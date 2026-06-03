"use client";

import { useEffect, useState } from "react";
import { ArrowUpDown, VolumeX } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useI18n } from "@/lib/i18n";
import { Badge, type BadgeProps } from "@/components/ui/badge";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { DataTable, type Column } from "@/components/ui/data-table";

type Variant = NonNullable<BadgeProps["variant"]>;

const ROOM_BADGE: Record<string, Variant> = {
  clean: "success",
  occupied: "info",
  dirty: "danger",
  cleaning: "warning",
  maintenance: "neutral",
};
const RES_BADGE: Record<string, Variant> = {
  in_house: "success",
  booked: "info",
  checked_out: "neutral",
};

function useList<T>(path: string, key: string) {
  const { token } = useAuth();
  const [rows, setRows] = useState<T[] | null>(null);
  useEffect(() => {
    api(path, { token }).then((r) => setRows(r.ok ? r.data[key] : []));
  }, [path, key, token]);
  return rows;
}

function date(iso: string | null) {
  return iso ? new Date(iso).toLocaleDateString() : "—";
}

// --- Staff ---------------------------------------------------------------
type Staff = { id: string; name: string; email: string; role_label: string; is_active: boolean };

export function StaffList() {
  const { t } = useI18n();
  const rows = useList<Staff>("/staff", "staff");
  const [status, setStatus] = useState("all");
  const filtered =
    rows && status !== "all" ? rows.filter((r) => (status === "active") === r.is_active) : rows;

  const columns: Column<Staff>[] = [
    { key: "name", header: t("staff"), render: (r) => <span className="font-medium">{r.name}</span> },
    { key: "email", header: t("email"), render: (r) => <span className="font-mono text-xs text-muted-foreground">{r.email}</span> },
    { key: "role_label", header: t("role") },
    {
      key: "is_active",
      header: t("status"),
      render: (r) => (
        <Badge variant={r.is_active ? "success" : "danger"}>
          {r.is_active ? t("active") : t("blocked")}
        </Badge>
      ),
    },
  ];

  return (
    <DataTable
      rows={filtered}
      columns={columns}
      searchPlaceholder={t("staff")}
      emptyText={t("no_results")}
      toolbar={
        <div className="w-36">
          <Select value={status} onValueChange={setStatus}>
            <SelectTrigger>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">{t("any")}</SelectItem>
              <SelectItem value="active">{t("active")}</SelectItem>
              <SelectItem value="blocked">{t("blocked")}</SelectItem>
            </SelectContent>
          </Select>
        </div>
      }
    />
  );
}

// --- Guests --------------------------------------------------------------
type Guest = {
  id: string;
  name: string;
  email: string | null;
  phone: string | null;
  current_room: number | null;
  in_house: boolean;
};

export function GuestList() {
  const { t } = useI18n();
  const rows = useList<Guest>("/reception/guests", "guests");
  const [scope, setScope] = useState("all");
  const filtered = rows && scope === "in_house" ? rows.filter((r) => r.in_house) : rows;

  const columns: Column<Guest>[] = [
    { key: "name", header: t("lbl_guest"), render: (r) => <span className="font-medium">{r.name}</span> },
    { key: "email", header: t("email"), render: (r) => <span className="font-mono text-xs text-muted-foreground">{r.email ?? "—"}</span> },
    { key: "phone", header: t("phone"), render: (r) => <span className="text-muted-foreground">{r.phone ?? "—"}</span> },
    {
      key: "current_room",
      header: t("lbl_room"),
      render: (r) =>
        r.in_house ? <Badge variant="success">#{r.current_room}</Badge> : <span className="text-muted-foreground">—</span>,
    },
  ];

  return (
    <DataTable
      rows={filtered}
      columns={columns}
      searchPlaceholder={t("lbl_guest")}
      emptyText={t("no_results")}
      toolbar={
        <div className="w-36">
          <Select value={scope} onValueChange={setScope}>
            <SelectTrigger>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">{t("any")}</SelectItem>
              <SelectItem value="in_house">{t("occupied")}</SelectItem>
            </SelectContent>
          </Select>
        </div>
      }
    />
  );
}

// --- Rooms ---------------------------------------------------------------
type Room = {
  room_no: number;
  room_type: string;
  floor: number;
  status: string;
  near_elevator: boolean;
  quiet_zone: boolean;
  guest_name: string | null;
};

export function RoomList() {
  const { t } = useI18n();
  const rows = useList<Room>("/reception/rooms", "rooms");
  const [status, setStatus] = useState("all");
  const filtered = rows && status !== "all" ? rows.filter((r) => r.status === status) : rows;

  const columns: Column<Room>[] = [
    { key: "room_no", header: t("lbl_room"), render: (r) => <span className="font-bold">{r.room_no}</span> },
    { key: "room_type", header: t("lbl_type"), render: (r) => <span className="capitalize">{r.room_type}</span> },
    { key: "floor", header: t("filter_floor"), render: (r) => `${r.floor}F` },
    { key: "status", header: t("status"), render: (r) => <Badge variant={ROOM_BADGE[r.status] ?? "neutral"}>{r.status}</Badge> },
    {
      key: "attrs",
      header: "",
      render: (r) => (
        <div className="flex gap-1">
          {r.near_elevator && <ArrowUpDown className="h-3.5 w-3.5 text-blue-400" />}
          {r.quiet_zone && <VolumeX className="h-3.5 w-3.5 text-emerald-400" />}
        </div>
      ),
    },
    { key: "guest_name", header: t("guest"), render: (r) => <span className="text-muted-foreground">{r.guest_name ?? "—"}</span> },
  ];

  return (
    <DataTable
      rows={filtered}
      columns={columns}
      searchPlaceholder={t("rooms")}
      emptyText={t("no_results")}
      toolbar={
        <div className="w-40">
          <Select value={status} onValueChange={setStatus}>
            <SelectTrigger>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">{t("any")}</SelectItem>
              {Object.keys(ROOM_BADGE).map((s) => (
                <SelectItem key={s} value={s}>
                  {s}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
      }
    />
  );
}

// --- Bookings ------------------------------------------------------------
type Booking = {
  id: string;
  guest_name: string;
  room_no: number;
  room_type: string;
  check_in: string | null;
  check_out: string | null;
  status: string;
};

export function BookingList() {
  const { t } = useI18n();
  const rows = useList<Booking>("/reception/reservations", "reservations");
  const [status, setStatus] = useState("all");
  const filtered = rows && status !== "all" ? rows.filter((r) => r.status === status) : rows;

  const columns: Column<Booking>[] = [
    { key: "guest_name", header: t("lbl_guest"), render: (r) => <span className="font-medium">{r.guest_name}</span> },
    { key: "room_no", header: t("lbl_room"), render: (r) => <span className="font-mono">#{r.room_no}</span> },
    { key: "room_type", header: t("lbl_type"), render: (r) => <span className="capitalize text-muted-foreground">{r.room_type}</span> },
    { key: "check_in", header: t("rcpt_checkin"), render: (r) => <span className="text-muted-foreground">{date(r.check_in)}</span> },
    { key: "check_out", header: t("rcpt_checkout"), render: (r) => <span className="text-muted-foreground">{date(r.check_out)}</span> },
    { key: "status", header: t("status"), render: (r) => <Badge variant={RES_BADGE[r.status] ?? "neutral"}>{r.status.replace("_", " ")}</Badge> },
  ];

  return (
    <DataTable
      rows={filtered}
      columns={columns}
      searchPlaceholder={t("lbl_guest")}
      emptyText={t("no_results")}
      toolbar={
        <div className="w-40">
          <Select value={status} onValueChange={setStatus}>
            <SelectTrigger>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">{t("any")}</SelectItem>
              {Object.keys(RES_BADGE).map((s) => (
                <SelectItem key={s} value={s}>
                  {s.replace("_", " ")}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
      }
    />
  );
}
