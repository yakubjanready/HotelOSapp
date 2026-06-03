"use client";

import { createContext, useContext, useEffect, useState, ReactNode } from "react";

export type Lang = "en" | "uz" | "ru";

// Minimal in-app dictionary (EN / UZ / RU). A larger app would use next-intl.
const DICT: Record<string, Record<Lang, string>> = {
  app_title: { en: "HotelOS", uz: "HotelOS", ru: "HotelOS" },
  subtitle: {
    en: "Operations Console",
    uz: "Operatsiyalar konsoli",
    ru: "Операционная консоль",
  },
  email: { en: "Email", uz: "Email", ru: "Эл. почта" },
  password: { en: "Password", uz: "Parol", ru: "Пароль" },
  sign_in: { en: "Sign in", uz: "Kirish", ru: "Войти" },
  signing_in: { en: "Signing in…", uz: "Kirilmoqda…", ru: "Вход…" },
  logout: { en: "Log out", uz: "Chiqish", ru: "Выход" },
  rooms: { en: "Rooms", uz: "Xonalar", ru: "Номера" },
  orders: { en: "Active Orders", uz: "Faol buyurtmalar", ru: "Активные заказы" },
  issues: { en: "Open Issues", uz: "Ochiq muammolar", ru: "Открытые заявки" },
  total_rooms: { en: "Total", uz: "Jami", ru: "Всего" },
  occupied: { en: "Occupied", uz: "Band", ru: "Занято" },
  available: { en: "Available", uz: "Bo'sh", ru: "Свободно" },
  cleaning: { en: "Dirty + Cleaning", uz: "Iflos + Tozalash", ru: "Уборка" },
  open_issues: { en: "Open Issues", uz: "Muammolar", ru: "Заявки" },
  active_orders: { en: "Active Orders", uz: "Buyurtmalar", ru: "Заказы" },
  connected: { en: "Live", uz: "Jonli", ru: "Онлайн" },
  disconnected: { en: "Offline", uz: "Uzilgan", ru: "Оффлайн" },
  no_orders: { en: "No active orders", uz: "Faol buyurtma yo'q", ru: "Нет активных заказов" },
  no_issues: { en: "No open issues", uz: "Ochiq muammo yo'q", ru: "Нет открытых заявок" },
  no_access: {
    en: "Your role has no operational panels.",
    uz: "Rolingizda operatsion panel yo'q.",
    ru: "Для вашей роли нет панелей.",
  },
  guest: { en: "Guest", uz: "Mehmon", ru: "Гость" },
  act_checkin: { en: "Check in", uz: "Joylashtirish", ru: "Заселить" },
  act_checkout: { en: "Check out", uz: "Chiqarish", ru: "Выселить" },
  act_clean: { en: "Clean", uz: "Tozalash", ru: "Убрать" },
  act_advance: { en: "Advance", uz: "Keyingi", ru: "Далее" },
  act_resolve: { en: "Resolve", uz: "Hal qilish", ru: "Закрыть" },
  act_report: { en: "Report issue", uz: "Muammo qo'shish", ru: "Создать заявку" },
  act_order: { en: "Place order", uz: "Buyurtma berish", ru: "Создать заказ" },
  lbl_room: { en: "Room", uz: "Xona", ru: "Номер" },
  lbl_urgency: { en: "Urgency", uz: "Shoshilinchlik", ru: "Срочность" },
  lbl_guest: { en: "Guest name", uz: "Mehmon ismi", ru: "Имя гостя" },
  lbl_type: { en: "Room type", uz: "Xona turi", ru: "Тип номера" },
  lbl_items: { en: "Items", uz: "Taomlar", ru: "Позиции" },
  folio: { en: "Folio", uz: "Hisob", ru: "Счёт" },
  pay: { en: "Pay balance", uz: "Qoldiqni to'lash", ru: "Оплатить" },
  close: { en: "Close", uz: "Yopish", ru: "Закрыть" },
  paid_ok: { en: "Payment recorded", uz: "To'lov qayd etildi", ru: "Платёж записан" },
  f_room: { en: "Room charge", uz: "Xona to'lovi", ru: "Проживание" },
  f_services: { en: "Services", uz: "Xizmatlar", ru: "Услуги" },
  f_tax: { en: "Tax", uz: "Soliq", ru: "Налог" },
  f_total: { en: "Total", uz: "Jami", ru: "Итого" },
  f_paid: { en: "Paid", uz: "To'langan", ru: "Оплачено" },
  f_balance: { en: "Balance", uz: "Qoldiq", ru: "Остаток" },
  concierge: { en: "Concierge", uz: "Konsyerj", ru: "Консьерж" },
  lbl_kind: { en: "Kind", uz: "Turi", ru: "Тип" },
  lbl_details: { en: "Details", uz: "Tafsilot", ru: "Детали" },
  no_concierge: { en: "No open requests", uz: "Ochiq so'rov yo'q", ru: "Нет заявок" },
  admin: { en: "Admin", uz: "Admin", ru: "Админ" },
  back: { en: "← Dashboard", uz: "← Panel", ru: "← Панель" },
  kpi_occupancy: { en: "Occupancy", uz: "Bandlik", ru: "Загрузка" },
  kpi_adr: { en: "ADR", uz: "ADR", ru: "ADR" },
  kpi_revpar: { en: "RevPAR", uz: "RevPAR", ru: "RevPAR" },
  kpi_revenue: { en: "Revenue", uz: "Daromad", ru: "Выручка" },
  audit_log: { en: "Audit Log", uz: "Audit jurnali", ru: "Журнал аудита" },
  settings_title: { en: "Settings", uz: "Sozlamalar", ru: "Настройки" },
  call_concierge: { en: "Call", uz: "Qo'ng'iroq", ru: "Звонок" },
  incoming_call: { en: "Incoming call from", uz: "Kelayotgan qo'ng'iroq:", ru: "Входящий звонок от" },
  join: { en: "Join", uz: "Qo'shilish", ru: "Присоединиться" },
  users: { en: "Users", uz: "Foydalanuvchilar", ru: "Пользователи" },
  add_user: { en: "Add user", uz: "Foydalanuvchi qo'shish", ru: "Добавить" },
  edit_user: { en: "Edit user", uz: "Tahrirlash", ru: "Редактировать" },
  full_name: { en: "Full name", uz: "To'liq ism", ru: "Полное имя" },
  role: { en: "Role", uz: "Rol", ru: "Роль" },
  status: { en: "Status", uz: "Holat", ru: "Статус" },
  active: { en: "Active", uz: "Faol", ru: "Активен" },
  blocked: { en: "Blocked", uz: "Bloklangan", ru: "Заблокирован" },
  block: { en: "Block", uz: "Bloklash", ru: "Заблокировать" },
  activate: { en: "Activate", uz: "Faollashtirish", ru: "Активировать" },
  edit: { en: "Edit", uz: "Tahrir", ru: "Изм." },
  save: { en: "Save", uz: "Saqlash", ru: "Сохранить" },
  create: { en: "Create", uz: "Yaratish", ru: "Создать" },
  pwd_reset_opt: {
    en: "New password (optional)",
    uz: "Yangi parol (ixtiyoriy)",
    ru: "Новый пароль (необязательно)",
  },
  no_users: { en: "No users", uz: "Foydalanuvchi yo'q", ru: "Нет пользователей" },
  user_created: { en: "User created", uz: "Foydalanuvchi yaratildi", ru: "Пользователь создан" },
  user_saved: { en: "Changes saved", uz: "O'zgarishlar saqlandi", ru: "Изменения сохранены" },
  actions: { en: "Actions", uz: "Amallar", ru: "Действия" },
};

type I18nState = { lang: Lang; setLang: (l: Lang) => void; t: (key: string) => string };
const I18nContext = createContext<I18nState | null>(null);
const STORAGE_KEY = "hotelos.lang";

export function I18nProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>("en");

  useEffect(() => {
    const saved = localStorage.getItem(STORAGE_KEY) as Lang | null;
    if (saved === "en" || saved === "uz" || saved === "ru") setLangState(saved);
  }, []);

  function setLang(l: Lang) {
    setLangState(l);
    localStorage.setItem(STORAGE_KEY, l);
  }

  function t(key: string) {
    return DICT[key]?.[lang] ?? key;
  }

  return <I18nContext.Provider value={{ lang, setLang, t }}>{children}</I18nContext.Provider>;
}

export function useI18n() {
  const ctx = useContext(I18nContext);
  if (!ctx) throw new Error("useI18n must be used within I18nProvider");
  return ctx;
}
