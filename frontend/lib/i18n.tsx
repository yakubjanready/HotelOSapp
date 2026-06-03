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
  receipt_title: { en: "Check-in Receipt", uz: "Joylashuv cheki", ru: "Чек заселения" },
  print: { en: "Print", uz: "Chop etish", ru: "Печать" },
  rcpt_login: { en: "Login", uz: "Login", ru: "Логин" },
  rcpt_password: {
    en: "Password (one-time)",
    uz: "Parol (bir martalik)",
    ru: "Пароль (одноразовый)",
  },
  rcpt_wifi: { en: "Wi-Fi", uz: "Wi-Fi", ru: "Wi-Fi" },
  rcpt_wifi_pass: { en: "Wi-Fi password", uz: "Wi-Fi paroli", ru: "Пароль Wi-Fi" },
  rcpt_checkin: { en: "Check-in", uz: "Kelish", ru: "Заезд" },
  rcpt_checkout: { en: "Check-out", uz: "Ketish", ru: "Выезд" },
  on_departure: { en: "On departure", uz: "Ketishda", ru: "При выезде" },
  rcpt_keep_safe: {
    en: "Keep this slip — the password is shown only once.",
    uz: "Bu chekni saqlang — parol faqat bir marta ko'rsatiladi.",
    ru: "Сохраните чек — пароль показывается только один раз.",
  },
  my_stay: { en: "My Stay", uz: "Mening xonam", ru: "Моё проживание" },
  welcome: { en: "Welcome", uz: "Xush kelibsiz", ru: "Добро пожаловать" },
  your_charges: { en: "Charges", uz: "Hisob-kitob", ru: "Начисления" },
  no_charges: { en: "No charges yet", uz: "Hozircha hisob yo'q", ru: "Пока нет начислений" },
  portal_order: { en: "Order room service", uz: "Buyurtma berish", ru: "Заказать обслуживание" },
  portal_concierge: { en: "Request concierge", uz: "Konsyerj so'rovi", ru: "Запрос консьержа" },
  send: { en: "Send", uz: "Yuborish", ru: "Отправить" },
  auto_checkin: { en: "Auto check-in", uz: "Avto joylash", ru: "Авто-заселение" },
  choose_room: { en: "Choose room", uz: "Xona tanlash", ru: "Выбрать номер" },
  free_rooms: { en: "Free rooms", uz: "Bo'sh xonalar", ru: "Свободные номера" },
  filter_floor: { en: "Floor", uz: "Qavat", ru: "Этаж" },
  filter_elevator: { en: "Elevator", uz: "Lift", ru: "Лифт" },
  filter_stairs: { en: "Stairs", uz: "Zinapoya", ru: "Лестница" },
  filter_quiet: { en: "Quiet zone", uz: "Tinch hudud", ru: "Тихая зона" },
  any: { en: "Any", uz: "Farqi yo'q", ru: "Любой" },
  yes: { en: "Yes", uz: "Ha", ru: "Да" },
  no: { en: "No", uz: "Yo'q", ru: "Нет" },
  recommended: { en: "Recommended", uz: "Tavsiya", ru: "Рекомендуется" },
  prefer_quiet: { en: "Prefer quiet", uz: "Tinchroq", ru: "Тише" },
  pick_here: { en: "Check in here", uz: "Shu yerga", ru: "Заселить сюда" },
  near_elevator_short: { en: "Elevator", uz: "Lift", ru: "Лифт" },
  cleaned: { en: "Cleaned", uz: "Tozalangan", ru: "Убран" },
  no_free_rooms: { en: "No matching free rooms", uz: "Mos bo'sh xona yo'q", ru: "Нет подходящих номеров" },
  need_name_first: {
    en: "Enter the guest name first",
    uz: "Avval mehmon ismini kiriting",
    ru: "Сначала введите имя гостя",
  },
  menu: { en: "Menu", uz: "Menyu", ru: "Меню" },
  manage_menu: { en: "Manage menu", uz: "Menyu boshqaruvi", ru: "Управление меню" },
  add_item: { en: "Add item", uz: "Taom qo'shish", ru: "Добавить блюдо" },
  edit_item: { en: "Edit item", uz: "Taomni tahrirlash", ru: "Изменить блюдо" },
  item_name: { en: "Name", uz: "Nomi", ru: "Название" },
  menu_category: { en: "Category", uz: "Kategoriya", ru: "Категория" },
  menu_price: { en: "Price", uz: "Narx", ru: "Цена" },
  menu_available: { en: "Available", uz: "Mavjud", ru: "В наличии" },
  unavailable: { en: "Unavailable", uz: "Mavjud emas", ru: "Нет в наличии" },
  image_url: { en: "Image URL", uz: "Rasm havolasi", ru: "Ссылка на фото" },
  cart: { en: "Cart", uz: "Savatcha", ru: "Корзина" },
  empty_cart: { en: "Your cart is empty", uz: "Savatcha bo'sh", ru: "Корзина пуста" },
  place_order: { en: "Place order", uz: "Buyurtma berish", ru: "Оформить заказ" },
  total_lbl: { en: "Total", uz: "Jami", ru: "Итого" },
  no_menu: { en: "No menu items", uz: "Menyu bo'sh", ru: "Меню пусто" },
  delete: { en: "Delete", uz: "O'chirish", ru: "Удалить" },
  my_tasks_title: { en: "My Cleaning Tasks", uz: "Mening topshiriqlarim", ru: "Мои задачи" },
  all_tasks_title: { en: "Cleaning Tasks", uz: "Tozalash topshiriqlari", ru: "Задачи уборки" },
  start_cleaning: { en: "Start", uz: "Boshlash", ru: "Начать" },
  finish_photo: { en: "Finish (photo)", uz: "Tugatish (foto)", ru: "Завершить (фото)" },
  overdue: { en: "Overdue", uz: "Muddati o'tgan", ru: "Просрочено" },
  no_my_tasks: { en: "No tasks assigned to you", uz: "Sizga topshiriq yo'q", ru: "Нет задач" },
  no_tasks: { en: "No active cleaning tasks", uz: "Faol topshiriq yo'q", ru: "Нет активных задач" },
  activity: { en: "Activity", uz: "Faollik", ru: "Активность" },
  activity_board: { en: "Staff Activity", uz: "Xodimlar faolligi", ru: "Активность персонала" },
  staff: { en: "Staff", uz: "Xodim", ru: "Сотрудник" },
  act_action: { en: "Doing", uz: "Amal", ru: "Действие" },
  act_since: { en: "Since", uz: "Boshlandi", ru: "С" },
  online: { en: "Online", uz: "Onlayn", ru: "Онлайн" },
  offline: { en: "Offline", uz: "Oflayn", ru: "Оффлайн" },
  no_activity: { en: "No staff online", uz: "Onlayn xodim yo'q", ru: "Нет персонала онлайн" },
  clock_in: { en: "Clock in", uz: "Smenani boshlash", ru: "Начать смену" },
  clock_out: { en: "Clock out", uz: "Smenani tugatish", ru: "Завершить смену" },
  on_shift: { en: "On shift", uz: "Smenada", ru: "На смене" },
  clock_reason: { en: "Reason (optional)", uz: "Sabab (ixtiyoriy)", ru: "Причина (необяз.)" },
  team: { en: "Team", uz: "Jamoa", ru: "Команда" },
  leaderboard: { en: "Leaderboard", uz: "Reyting", ru: "Рейтинг" },
  completed_tasks: { en: "Completed", uz: "Bajarilgan", ru: "Выполнено" },
  avg_time: { en: "Avg time", uz: "O'rtacha vaqt", ru: "Среднее время" },
  on_time: { en: "On-time", uz: "O'z vaqtida", ru: "Вовремя" },
  shifts_log: { en: "Attendance", uz: "Davomat", ru: "Посещаемость" },
  warnings_log: { en: "Warnings", uz: "Ogohlantirishlar", ru: "Предупреждения" },
  warn: { en: "Warn", uz: "Ogohlantirish", ru: "Предупредить" },
  issue_warning: { en: "Issue warning", uz: "Ogohlantirish berish", ru: "Вынести предупреждение" },
  warning_message: { en: "Message", uz: "Xabar", ru: "Сообщение" },
  no_shifts: { en: "No shifts yet", uz: "Smena yo'q", ru: "Нет смен" },
  no_warnings: { en: "No warnings", uz: "Ogohlantirish yo'q", ru: "Нет предупреждений" },
  arrivals: { en: "Arrivals", uz: "Kelganlar", ru: "Прибытия" },
  departures: { en: "Departures", uz: "Ketganlar", ru: "Выезды" },
  flow_title: { en: "Guest flow (7 days)", uz: "Mijoz oqimi (7 kun)", ru: "Поток гостей (7 дней)" },
  phone: { en: "Phone", uz: "Telefon", ru: "Телефон" },
  no_results: { en: "No results", uz: "Natija yo'q", ru: "Нет результатов" },
  bookings: { en: "Bookings", uz: "Bronlar", ru: "Брони" },
  staff_list: { en: "Staff", uz: "Xodimlar", ru: "Сотрудники" },
  guests_list: { en: "Guests", uz: "Mijozlar", ru: "Гости" },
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
