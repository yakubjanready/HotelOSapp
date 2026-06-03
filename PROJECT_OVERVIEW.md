# 🏨 HotelOS — Korporativ mehmonxona boshqaruv tizimi (PMS)

Real vaqtli, mikroservis arxitekturasidagi to'laqonli mehmonxona boshqaruv
platformasi. **Bitta buyruq** (`docker compose up`) bilan **17 ta konteyner**
ko'tariladi va to'liq ishlaydi. Servislar bir-birini to'g'ridan-to'g'ri
chaqirmaydi — hammasi **noldan yozilgan maxsus TCP message-broker** orqali
hodisalar (events) bilan muloqot qiladi.

---

## 1. Texnologiyalar

| Qatlam | Texnologiya |
|---|---|
| Backend | Python 3.11, FastAPI, SQLAlchemy 2.0 (async + sync), Alembic |
| Ma'lumotlar bazasi | PostgreSQL 16 (6 migratsiya) |
| Cache / presence / sessiya | Redis 7 |
| Message bus | Maxsus TCP broker (noldan, tashqi kutubxonasiz) |
| Auth | JWT RS256, Argon2id |
| Frontend | Next.js 14 (App Router, TypeScript), Tailwind CSS |
| Video | LiveKit (self-hosted WebRTC SFU) |
| Konteynerlash | Docker Compose (17 servis) |
| To'lov | Stripe (mock-fallback) |
| Email / SMS | SendGrid / Twilio (mock-fallback) |

---

## 2. Arxitektura (17 konteyner)

```
   Brauzer (Next.js :3000)
        │ HTTPS              │ WebSocket
        ▼                    ▼
 ┌──────────────────┐   ┌─────────────────────┐
 │ API Gateway :8080│   │ Realtime Gateway    │
 │ JWT + RBAC +     │   │ :8000 (jonli WS push)│
 │ proxy + audit    │   └─────────────────────┘
 └────────┬─────────┘
   ┌───────┼─────────┬──────────┬──────────┬─────────┬─────────┐
 Auth  Reception Housekeeping RoomSvc Maintenance Billing Concierge
:8001  :9001     :9002        :9003   :9006       :9004   :9200
   Admin :9300   Video :9100   Notifications (worker)
        │
 ┌──────┴──────────────────────────────────────────────┐
 │  Custom Broker :9000  (pub/sub event bus)            │
 └──────────────────────────────────────────────────────┘
   PostgreSQL · Redis · LiveKit :7880 · seeder (one-shot)
```

**Ikki shlyuz:**
- **API Gateway** — brauzer uchun yagona kirish: JWT'ni tekshiradi, RBAC
  qo'llaydi, so'rovni tegishli servisga proxy qiladi, har bir mutatsiyani audit
  qiladi.
- **Realtime Gateway** — barcha hodisalarga obuna bo'lib, jonli holatni
  WebSocket orqali brauzerga uzatadi.

### Portlar
| Komponent | Port |
|---|---|
| Frontend (Next.js) | 3000 |
| API Gateway (BFF) | 8080 |
| Realtime Gateway (dashboard WS) | 8000 |
| Auth | 8001 |
| Reception | 9001 |
| Housekeeping | 9002 |
| Room Service | 9003 |
| Billing | 9004 |
| Maintenance | 9006 |
| Video | 9100 |
| Concierge | 9200 |
| Admin (reports/audit/settings) | 9300 |
| Broker | 9000 |
| Postgres | 5435 → 5432 (ichkarida) |
| Redis | 6379 |
| LiveKit | 7880 (+7881 TCP, 7882/udp) |
| Notifications | — (HTTP yo'q, worker) |

---

## 3. Foydalanuvchi rollari (RBAC — 10 rol)

Har bir rol faqat o'z ruxsatlariga (`module:action`) mos panellar va amallarni
ko'radi. **68 ruxsat** (17 modul × 4 amal), **10 demo hisob** Argon2 bilan.

| Rol | Asosiy huquqlar |
|---|---|
| Super Admin | Hamma narsa (`*:*`) — userlar, sozlamalar, audit |
| General Manager | Barcha operatsiyalar + hisobotlar (sozlamalardan tashqari) |
| Receptionist | Check-in/out, xona tayinlash, folio, video |
| Housekeeping Supervisor | Tozalash topshiriqlari, xona holati |
| Housekeeper | Faqat tozalash |
| Room Service | Buyurtmalar, menyu |
| Maintenance Supervisor | Texnik navbat, texniklar |
| Technician | Tayinlangan ish-buyruqlar |
| Concierge | Mehmon so'rovlari, video |
| Guest | Self-service (bron, xizmat, folio, video) |

### Demo hisoblar (faqat dev)
| Email | Parol | Rol |
|---|---|---|
| superadmin@hotelos.dev | Admin!2026 | Super Admin |
| manager@hotelos.dev | Manager!2026 | General Manager |
| reception@hotelos.dev | Reception!2026 | Receptionist |
| housekeeping@hotelos.dev | House!2026 | Housekeeping Supervisor |
| cleaner@hotelos.dev | Cleaner!2026 | Housekeeper |
| roomservice@hotelos.dev | Service!2026 | Room Service |
| maintenance@hotelos.dev | Maint!2026 | Maintenance Supervisor |
| technician@hotelos.dev | Tech!2026 | Technician |
| concierge@hotelos.dev | Concierge!2026 | Concierge |
| guest@hotelos.dev | Guest!2026 | Guest |

---

## 4. Modullar va funksiyalar

- **🔐 Auth & RBAC** — Login, JWT access (15 daq) + rotating refresh (Redis'da
  revoke), Argon2id parol, RS256 (servislar Auth'siz, public key bilan
  tekshiradi). Ikki qatlamli himoya: gateway (coarse) + servis (fine
  `require_permission`).
- **🛎 Reception** — Xona tayinlash algoritmi (eng uzoq toza xona + qavat/lift
  afzalligi), check-in/out, hisob-kitob. Concurrency: `SELECT … FOR UPDATE`
  bilan ikki check-in hech qachon bir xonani band qilmaydi.
- **🧹 Housekeeping** — Tozalash navbati, ikki bosqichli tozalash
  (CLEANING→CLEAN), xona holati doskasi.
- **🍽 Room Service** — Menyu (21 taom DB'da), buyurtma sikli
  (RECEIVED→PREPARING→DELIVERING→DELIVERED), yetkazilganda avtomatik mehmon
  hisobiga to'lov qo'shilishi.
- **🔧 Maintenance** — Ustuvorlik navbati (Kritik=1 … Past=4), texniklarga
  avtomatik tayinlash, hal qilish.
- **💳 Billing & Folio** — Jonli folio (xona × tunlar + xizmatlar − chegirma +
  10% soliq), Stripe to'lov (kalitsiz mock).
- **🛗 Concierge** — Mehmon so'rovlari (spa/restoran/transport/uyg'otish),
  requested→in_progress→done lifecycle.
- **📧 Notifications** — Hodisalarga obuna bo'lib email/SMS/in-app yuboradi
  (SendGrid/Twilio mock), `notifications` jadvaliga yozadi.
- **📹 Video qo'ng'iroqlar** — LiveKit orqali mehmon ↔ konsyerj/qabul video;
  token generatsiyasi, kelayotgan qo'ng'iroq banneri.
- **📊 Admin** — Reports/analitika (bandlik, ADR, RevPAR, daromad), audit log
  (kim/nima/qachon), settings.
- **📡 Real-time Dashboard** — Barcha holat sahifa yangilashsiz jonli.

---

## 5. Asosiy API endpointlar (gateway orqali, `:8080`)

```
POST /auth/login                 # {email, password} -> {access_token, refresh_token, user}
POST /auth/refresh               # token rotatsiyasi
POST /auth/logout
GET  /auth/me

POST /reception/checkin          # {room_type, guest_name, floor_pref?, proximity_pref?}
POST /reception/checkout/{room}  # {extras?}
GET  /reception/rooms

POST /housekeeping/clean/{room}
GET  /housekeeping/queue

POST /roomservice/order          # {room_no, items[]}
POST /roomservice/order/{id}/advance
GET  /roomservice/orders

POST /maintenance/report         # {room_no, urgency}
POST /maintenance/resolve/{id}
GET  /maintenance/issues

GET  /billing/folio/{room}
POST /billing/folio/{room}/pay   # {amount?}  (Stripe yoki mock)

POST /concierge/request          # {room_no, kind, details}
POST /concierge/request/{id}/advance
GET  /concierge/requests

POST /video/call                 # {target_role} -> {room, ws_url, token}
POST /video/token                # {room}
POST /video/end                  # {room}

GET  /reports/summary            # KPI: occupancy, ADR, RevPAR, revenue
GET  /audit
GET  /settings  ·  PUT /settings/{key}
```

Har bir yopiq endpoint `require_permission("module:action")` bilan himoyalangan;
`/auth/login` va `/auth/refresh` ochiq. Realtime: `ws://localhost:8000/ws?token=<JWT>`.

---

## 6. Xavfsizlik

- **Argon2id** parol xeshlash (memory-hard).
- **JWT RS256** — private key bilan imzo, public key bilan tekshirish.
- **Ikki qatlamli RBAC** (defense-in-depth: gateway + servis).
- **Audit log** — har bir autentifikatsiyalangan mutatsiya yoziladi.
- **Ma'lumotlar minimizatsiyasi** — pasport/to'lov tafsilotlari brauzerga
  umuman yuborilmaydi.
- **Global xato ishlovchisi** — xom stek izi hech qachon foydalanuvchiga
  chiqmaydi (faqat ichki log).
- **Validatsiya** — barcha tashqi kirishlar tekshiriladi.
- **Kalitlar `.env` da** — kodda hardcode yo'q, `.gitignore` da.

---

## 7. Ma'lumotlar bazasi (PostgreSQL)

26+ jadval, **egalik tamoyili** (har servis faqat o'z jadvallariga yozadi):
`users, roles, permissions, role_permissions, rooms, room_types, guests,
reservations, charges, payments, menu_items, orders, order_items, technicians,
maintenance_requests, housekeeping_tasks, concierge_requests, notifications,
video_sessions, audit_logs, settings`.

**Seed:** 3 qavat 30 xona, 9 mehmon/bron, 21 menyu, 3 texnik, 10 user,
sozlamalar — **6 Alembic migratsiya** bilan boshqariladi.

---

## 8. Integratsiyalar (mock-fallback naqshi)

Har integratsiya interfeys ortida; **kalit yo'q bo'lsa mock rejimda** ishlaydi →
`docker compose up` nol real kalit bilan to'liq ishlaydi. Real rejimga o'tish =
faqat `.env` ga kalit qo'yish.

| Integratsiya | Kalit bo'lsa | Kalitsiz |
|---|---|---|
| Stripe (to'lov) | Real PaymentIntent | Mock (auto-succeeded) |
| SendGrid (email) | Real email | Mock (log + DB) |
| Twilio (SMS) | Real SMS | Mock (log + DB) |
| LiveKit (video) | Self-host (kalit shart emas) | — |

---

## 9. Ishga tushirish

```bash
cp .env.example .env        # bir marta
docker compose up --build   # butun tizim (17 konteyner)
```

- **Panel:** http://localhost:3000
- **Demo:** `superadmin@hotelos.dev / Admin!2026` (yoki yuqoridagi 10 rol)
- **To'xtatish:** `docker compose down` (`-v` bilan ma'lumotlar bazasi ham)

Mahalliy (Docker'siz) ishga tushirish va testlar uchun `README.md` ga qarang.

---

## 10. Sifat va testlar

- **TS-01…TS-09 acceptance testlari** — har bosqichda **9/9 PASS** (check-in,
  billing, cleaning, order, maintenance, concurrency TS-06, fine-grained RBAC
  TS-09, validatsiya, va h.k.). Haydovchi: `cd backend && python tests/scenarios.py`.
- **To'liq brauzer sayohati** — **16/16 PASS** (auth, jonli WS, harakatlar,
  folio/pay, RBAC, video, admin).
- `flake8` + `black` — **toza** (kodlash standarti dalili).
- **Atomik git tarixi** — har bosqich alohida, izohli commit.

---

## 11. Loyiha qanday qurilgani (bosqichma-bosqich)

| Bosqich | Mazmun |
|---|---|
| P0 | Monorepo, Postgres/Redis, Auth (JWT RS256, Argon2), API Gateway |
| P1 | 6 servis → PostgreSQL (FOR UPDATE concurrency), domen sxema, per-service RBAC |
| P2 | Next.js frontend (login, rol-panellar, jonli WS, i18n, operatsion harakatlar) |
| P3 | Billing/Folio + Stripe (mock-fallback) |
| P4 | Concierge + Notifications (email/SMS mock) |
| P5 | Video qo'ng'iroqlar (LiveKit self-host) |
| P6 | Reports/analytics (ADR/RevPAR), Audit log, Settings |

---

## 12. Sinab ko'rish yo'riqnomasi (baholash uchun)

http://localhost:3000 da turli rollar bilan kiring:

1. **Super Admin** → hamma panel + **Admin** (KPI, audit, sozlamalar).
2. **Receptionist** → xona check-in qiling → panel jonli yangilanadi → band
   xonada **Folio** → **Pay**.
3. **Housekeeper** → faqat xonalar; dirty xonada **Clean**; check-in yo'q (RBAC).
4. **Concierge** → so'rov yarating + **📞 Call** (video).
5. Yuqori o'ng burchakda **tilni** almashtiring (EN / UZ / RU).
6. **Ikkita brauzer oynasi** ochib, birida harakat qiling — ikkinchisida jonli
   yangilanishni ko'ring (sahifa yangilashsiz).
