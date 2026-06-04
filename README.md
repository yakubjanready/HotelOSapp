# HotelOS

Real-time hotel management system built with Python 3.11. Services communicate
asynchronously through a custom, in-house TCP message broker (no external broker
library). A live WebSocket dashboard shows the whole operation in real time.

## Tavsif

HotelOS bir mehmonxonaning kundalik operatsiyalarini — bron qilish, qabul,
xonalarni tozalash, xona xizmati va texnik xizmatni — muvofiqlashtiradi va
hammasini real vaqtli web-panelda ko'rsatadi. Har bir servis mustaqil va faqat
broker orqali muloqot qiladi (servislar bir-birini to'g'ridan-to'g'ri chaqirmaydi).

## Loyiha tuzilmasi (monorepo — servis-per-backend)

Har bir backend servis **mustaqil** — o'z papkasi, o'z `Dockerfile`, o'z
`requirements.txt` va o'z Docker image'iga ega. Ular **bitta umumiy PostgreSQL**
bazasini bo'lishadi, shuning uchun umumiy kutubxona (`common/`, `domain/`,
`auth/models.py`) har bir image'ga jamlanadi — ORM modellari bir xil bo'lishi
uchun. Servislar bir-birining kodini import qilmaydi; faqat broker (hodisalar)
va gateway (proxy) orqali muloqot qiladi.

```
HotelOS/
├── backend/
│   ├── requirements-base.txt       # umumiy kutubxona deps (har bir servis -r bilan oladi)
│   ├── Dockerfile                  # to'liq image — faqat migration/seed + lokal all-in-one
│   ├── common/ · domain/ · auth/models.py   # umumiy kutubxona (bitta DB)
│   ├── broker/      └─ Dockerfile           → hotelos-broker      (sof stdlib)
│   ├── auth/        └─ Dockerfile · requirements.txt   → hotelos-auth
│   ├── gateway/     └─ Dockerfile · requirements.txt   → hotelos-gateway
│   ├── dashboard/   └─ Dockerfile · requirements.txt   → hotelos-dashboard
│   └── services/<nom>/  __main__.py · Dockerfile · requirements.txt
│         reception · housekeeping · room_service · maintenance · billing
│         concierge · admin · video · media · notifications        → hotelos-<nom>
├── frontend/        # Next.js paneli
├── infra/           # Infratuzilma artefaktlari (kalitlar, konfig)
├── docker-compose.yml   # har bir servis o'z Dockerfile'idan, o'z image'i bilan
├── .env.example     # Barcha sozlamalar; nusxasini .env qiling
├── .flake8 · pyproject.toml
└── README.md · CLAUDE.md
```

> Yangi servis qo'shish: `backend/services/<nom>/` papkasini `__main__.py` +
> `Dockerfile` + `requirements.txt` bilan yarating va `docker-compose.yml` ga
> bitta blok qo'shing — boshqa servislarga tegmasdan.

## O'rnatish

```bash
cd backend
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Ishga tushirish (mahalliy)

Butun tizimni (broker + 4 servis + dashboard) bitta buyruq bilan ishga tushiring:

```bash
cd backend
python run_all.py
```

Broker birinchi bo'lib ishga tushadi, so'ng servislar; har bir komponentning porti
konsolda chiqadi. To'xtatish uchun **Ctrl+C** — hamma narsa toza yopiladi.

Operatsiyalar paneli: <http://127.0.0.1:8000> (API tokenni kiriting, so'ng ulanadi).

| Komponent      | Port  |
|----------------|-------|
| API Gateway (BFF) | 8080 |
| Auth           | 8001  |
| Broker         | 9000  |
| Reception      | 9001  |
| Housekeeping   | 9002  |
| Room Service   | 9003  |
| Maintenance    | 9006  |
| Dashboard      | 8000  |
| Postgres       | 5435 → 5432 (ichkarida) |
| Redis          | 6379  |

### Auth va API Gateway (P0)

Brauzer/tashqi mijozlar uchun yagona kirish — **API Gateway** (`:8080`). U JWT
(RS256) access tokenni public key bilan tekshiradi va so'rovni tegishli servisga
proxy qiladi. `/auth/login` va `/auth/refresh` ochiq; qolgan yo'llar token talab
qiladi. Misol:

```bash
# 1) Login (token oling)
TOKEN=$(curl -s localhost:8080/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"reception@hotelos.dev","password":"Reception!2026"}' \
  | python3 -c 'import sys,json; print(json.load(sys.stdin)["access_token"])')

# 2) Himoyalangan yo'l (gateway orqali)
curl -s localhost:8080/reception/rooms -H "Authorization: Bearer $TOKEN"
```

Demo hisoblar (faqat dev — parollar `backend/auth/seed.py` da, manba shu):

| Email | Parol | Rol |
| --- | --- | --- |
| `superadmin@hotelos.dev` | `Admin!2026` | Super Admin — barcha huquqlar, foydalanuvchi boshqaruvi |
| `manager@hotelos.dev` | `Manager!2026` | General Manager — **faqat ko'rish**: hisobot/statistika/monitoring + ogohlantirish |
| `reception@hotelos.dev` | `Reception!2026` | Receptionist |
| `housekeeping@hotelos.dev` | `House!2026` | Housekeeping Supervisor |
| `cleaner@hotelos.dev` · `cleaner2@…` · `cleaner3@…` | `Cleaner!2026` · `Cleaner2!2026` · `Cleaner3!2026` | Housekeeper (3 ta) |
| `maintenance@hotelos.dev` | `Maint!2026` | Maintenance Supervisor |
| `technician@hotelos.dev` · `technician2@…` · `technician3@…` | `Tech!2026` · `Tech2!2026` · `Tech3!2026` | Technician (3 ta) |
| `roomservice@hotelos.dev` · `kitchen@…` · `kitchen2@…` | `Service!2026` · `Kitchen!2026` · `Kitchen2!2026` | Room Service / oshxona (3 ta) |
| `concierge@hotelos.dev` | `Concierge!2026` | Concierge |
| `guest@hotelos.dev` | `Guest!2026` | Guest |

**Rollar va huquqlar.** *Super Admin* istalgan hisobni yaratadi/tahrirlaydi/
faollashtiradi/bloklaydi va rol tayinlaydi (`users:*`, faqat unda). *Manager*
operatsion mutatsiya qila olmaydi — faqat `:view` + `reports/audit/dashboard` +
`notifications:create` (ogohlantirish). **Immutability:** xodim bajargan ish
(`work_logs`) va yuklangan fotolar (`photos`) — append-only; ularda
update/delete hech bir rolda yo'q (super-admin wildcard ham bloklanadi —
`common/rbac.py`). Har bir mutatsiya gateway orqali `audit_logs` ga yoziladi.

**Foto dalil (media servisi).** Xodim bajargan ish uchun foto yuklaydi:
`POST /media` (multipart, faqat rasm — `jpeg/png/webp/gif`, ≤10 MiB, content-type
+ kengaytma + magic-byte tekshiruvi) → `{media_id, url}`. `GET /media/{id}` —
ko'rish (admin/manager/super-admin va yuklagan xodim). **DELETE yo'q** — fotolar
o'zgarmas. Yozuvlar `media_assets` jadvalida (`id, owner_id, kind, content_type,
byte_size, object_key, created_at`); baytlar **MinIO** (S3-mos) bucketida
saqlanadi, MinIO mavjud bo'lmasa servis avtomatik lokal volume'ga o'tadi
(`MEDIA_BACKEND`, kalitlar `.env`da). Yuklash `photos:create` (xodim),
ko'rish `photos:view`.

**Vaqtinchalik mehmon akkaunti + chek.** Check-in'da reception mehmonga GUEST
rolida vaqtinchalik hisob ochadi: qisqa login (masalan `room204`) + tasodifiy
parol (faqat bir marta — chekda ko'rsatiladi, bazada **xeshlangan** saqlanadi).
Javobda chop etiladigan **chek** qaytadi (ism, xona, login/parol, sana, Wi-Fi) —
frontendda "Print" tugmasi. Mehmon shu login bilan kirib **o'z portaliga**
(`/guest`) tushadi va faqat o'z xonasini ko'radi (`GET /reception/me`,
`guest_user_id` bo'yicha qatordan-qatorga scoping). Check-out'da hisob
**avtomatik bloklanadi** (`is_active=false` → keyingi login 401). Reception
↔ Auth servis-aro chaqiruvlar (`/auth/guest`, `/auth/guest/{id}/deactivate`).

**Xona tanlash (talablar + qo'lda).** Xonalar `quiet_zone` atributiga ega (lift
`near_elevator`, zinapoya/avariya chiqishidan uzoq). `GET /reception/rooms/free`
filtrlar bilan bo'sh xonalarni qaytaradi (`floor`, `near_elevator`, `quiet`,
`room_type`) va tizim tavsiya qilgan eng yaxshi xonani (`recommended`) belgilaydi.
Check-in ikki rejimda: **avtomatik** (`room_type` + `floor_pref`/`proximity_pref`/
`quiet_pref` → reyting bo'yicha tavsiya) yoki **qo'lda** (`room_no` override).
Har ikkalasi xona qatorini `SELECT … FOR UPDATE` bilan qulflaydi; band xona
tanlansa `409`. Reyting: tinch hudud (so'ralsa) → eng uzoq tozalangan → proximity.

**Markazsizlashtirilgan ovqat oqimi.** Menyu CRUD (Room Service): `GET/POST/PATCH/
DELETE /roomservice/menu` (boshqaruv `roomservice:update`, ko'rish `menu:view`) —
kategoriya, nom, narx, mavjudlik, rasm. Mijoz portalida menyudan savatcha →
`POST /roomservice/order` **to'g'ridan-to'g'ri oshxona navbatiga** (reception orqali
EMAS). Guest faqat **o'z xonasiga** buyurtma beradi (`guest_user_id` bo'yicha
scoping; mijoz yuborgan `room_no` e'tiborsiz qoldiriladi). Validatsiya: faqat
**mavjud** taom, kitchen **ish vaqti** (06:00–24:00 UTC), **miqdor** ≤ 20.
Oshxona paneli buyurtmani ilgarilatadi; `delivered` bo'lganda
`order.charged` → folio (mavjud broker oqimi).

**Avtomatlashtirilgan tozalash.** `room.vacated` → AVTOMATIK `housekeeping_task`
yaratiladi va **eng kam yuklangan tozalovchiga** tayinlanadi (round-robin);
tozalovchi in-app bildirishnoma oladi ("Please clean room X") va realtime WS
orqali topshiriqni ko'radi. Tozalovchi paneli faqat **o'z** topshiriqlarini
ko'rsatadi (`GET /housekeeping/mine`). "Boshladim" (`/tasks/{id}/start`) →
`started_at`, status `cleaning`, xona unga qulflanadi (boshqa tozalovchi →
`403`), `deadline = +1 soat`. "Tugatdim" (`/tasks/{id}/complete`) → **FOTO
majburiy** (media id tekshiriladi) → status `done`, xona `CLEAN`. 1 soatdan
oshsa **overdue** (admin `/housekeeping/tasks` da ko'radi). Bundan tashqari,
fon-tekshiruvchi (har 60s) muddati o'tgan tozalashlarni topib, tozalovchiga
**avtomatik ogohlantirish** beradi (`staff_warnings`, "System" + in-app
notification, bir marta) va bu uning **reytingiga** ta'sir qiladi (leaderboard
`overdue` soni). Yozuv va foto immutable (tahrirlash/o'chirish endpointi yo'q;
`photos:delete` taqiqlangan).

**Real-time xodimlar faollik doskasi.** Har bir ulangan xodim **presence**'i
Redis'da saqlanadi (`presence:{uid}`, 45s TTL heartbeat — onlayn?, ism, rol,
oxirgi ko'rinish). Realtime gateway (WS, `:8000`) presence'ni jonli ish bilan
(housekeeping `cleaning`, maintenance `repair`) birlashtirib **faollik doskasi**
push qiladi: kim, rol, xona, amal, qachondan beri, deadline/overdue. Doska
har 5s va har bir hodisada yangilanadi. **Faqat** `reports:view` egalari oladi
(super-admin wildcard + manager) — boshqa rollar ulanishida bu xabar
yuborilmaydi. Frontendda Admin → "Activity" tabida jonli jadval.

**Davomat, reyting va ogohlantirishlar.** Xodimlar **clock-in/clock-out**
qiladi (sabab + vaqt → `staff_shifts`; `POST /shifts/clock-in|clock-out`,
`attendance:create` — guest'da yo'q). Admin davomatni ko'radi (`GET /shifts`,
`attendance:view`). **Statistika** (`GET /reports/stats`): sana bo'yicha
kelgan/ketgan mijozlar, bandlik, daromad. **Leaderboard** (`GET /leaderboard`):
bajarilgan topshiriqlar soni, o'rtacha bajarish vaqti, o'z vaqtida % — faol
xodimlar reytingi (housekeeping `done` tasklaridan). **Ogohlantirish**:
manager yomon ishlagan xodimga `POST /warnings` (`warnings:create`) → append-only
`staff_warnings` yozuvi + in-app notification. Lekin manager/xodim bajarilgan
ishni yoki fotoni **o'zgartira/o'chira olmaydi** (immutability: edit/delete
endpoint yo'q, `housekeeping:update` manager'da yo'q, `photos:delete` taqiqlangan).
Frontendda: dashboard header'da clock tugmasi, Admin → "Team" tabida reyting +
davomat + ogohlantirishlar (warn tugmasi).

**Boshqaruv konsoli (Admin).** Toza, taxsiz, responsive UI — bo'limlar tab'larda:
**Hisobot** (KPI kartalar + **recharts** grafiklar: mijoz oqimi area-chart,
bandlik donut, ADR·RevPAR bar), **Faollik doskasi**, **Davomat/Reyting**,
**Xodimlar** (`GET /staff`), **Mijozlar** (`GET /reception/guests`), **Xonalar**
(`GET /reception/rooms`), **Bronlar** (`GET /reception/reservations`) — barchasi
qidiruv + filtrli shadcn jadvallar (`DataTable`). Super-admin'da qo'shimcha
**Users CRUD**, **Settings**, **Audit**. Konsolga faqat manager/super-admin
kiradi; manager hammasini **read-only** ko'radi + ogohlantirish beradi, lekin
xodim ishini/fotosini o'zgartira olmaydi (immutability).

**Rolga moslangan panellar.** `/dashboard` rol bo'yicha **fokuslangan** panel
ko'rsatadi: *Cleaner* — faqat o'z tozalash topshiriqlari (boshla/tugat/foto +
taymer); *Technician* — ish-buyruqlar + bajar/**foto** (`resolve` ixtiyoriy
foto bilan, media tekshiriladi); *Room Service* — oshxona navbati + menyu CRUD;
*Concierge* — so'rovlar + video; *Reception* — bo'sh xonalar + check-in/out +
chek + folio + bronlar. Supervisor/manager to'liq konsolni ko'radi. **Guest
portal** (`/guest`) kengaytirildi: mening qolishim, menyudan savatcha bilan
ovqat, tozalash/texnik/konsyerj so'rash + qabulga xabar (concierge `kind`'lari),
**folio + to'lov** (`billing:create`), **video qo'ng'iroq** — faqat o'z xonasi.

### Docker bilan ishga tushirish (tavsiya etiladi)

Butun tizim — infratuzilma (Postgres, Redis) + broker + 4 servis + dashboard —
bitta buyruq bilan. Real API kalit shart emas (kalitsiz integratsiyalar mock
rejimda):

```bash
cp .env.example .env      # bir marta
docker compose up --build
```

Har bir backend servis **o'z image'idan** quriladi (`hotelos-reception`,
`hotelos-housekeeping`, …; build konteksti `./backend`, har biri o'z
`Dockerfile`'i bilan). Migration/seed esa to'liq `hotelos-migrate` image'ida bir
marta ishlaydi. Servislar brokerga `broker`, umumiy bazaga `postgres:5432` xost
nomlari orqali ulanadi va faqat bog'liqliklar "healthy" bo'lgach ishga tushadi.
Panel <http://127.0.0.1:8000> da ochiladi.

```bash
docker compose build admin       # faqat bitta servisni qurish
docker compose up housekeeping   # faqat bittasini ishga tushirish
```

To'xtatish: `docker compose down` (`-v` bilan ma'lumotlar bazasi ham o'chadi).
Dockerlangan stack ustida testlar (portlar xostga ochilgan):

```bash
docker compose up -d --build           # fonda ko'tarish
cd backend && python tests/scenarios.py  # TS-01…TS-08 (8/8 PASS)
docker compose down                    # to'xtatish
```

> Eslatma: broker manzili `common/constants.py` da `HOTELOS_BROKER_HOST`
> orqali sozlanadi (mahalliy ishda `127.0.0.1`, compose'da `broker`), serverlar
> esa `HOTELOS_BIND_HOST` (`0.0.0.0`) ga bog'lanadi.

## Arxitektura

Custom broker + mustaqil servislar to'plami (har biri alohida backend/image,
umumiy DB). Batafsil `CLAUDE.md` da. Qisqacha: har bir servis
`common/broker_client.py` orqali brokerga ulanadi, hodisalarni nashr etadi va
obuna bo'ladi. Tashqi aktyorlar gateway (`:8080`) orqali REST bilan, panel esa
WebSocket orqali muloqot qiladi. Servislar bir-birini hech qachon
to'g'ridan-to'g'ri chaqirmaydi.

## Testlar

Tizim ishga tushgandan so'ng, boshqa terminalda `backend/` ichidan TS-01…TS-08
qabul stsenariylarini avtomatik haydovchini ishga tushiring:

```bash
cd backend
python tests/scenarios.py
```

Har bir stsenariy aniq yorliq va PASS/FAIL natijasi bilan chop etiladi.

## Debugging notes (disk raskadrovka jurnali)

**Race condition — bir vaqtda ikki check-in (TS-06).** FastAPI so'rovlarni thread
pool'da bajaradi va broker `room.status_changed` hodisalarini o'zining alohida
listener thread'ida yetkazadi. Shu sababli xona tayinlash, hisob-kitob va hodisa
ishlovchilari bitta xonaga bir vaqtda yozishi mumkin edi — natijada ikki check-in
bitta xonani band qilishi (lost update / race condition) xavfi bor edi.

*Tuzatish:* Reception'dagi inventar va mehmon yozuvlarining BARCHA o'zgarishlari
bitta `threading.Lock` bilan himoyalangan (`ReceptionService._lock`). Nomzodlarni
tanlash + `mark_occupied` + yozuvni saqlash bitta atomik blok ichida bajariladi,
shuning uchun ikki parallel check-in hech qachon bir xonani ololmaydi. Bu
`services/reception.py` dagi `_lock` izohida ham hujjatlashtirilgan. TS-06
stsenariysi buni tasdiqlaydi (8 parallel so'rov → har xil xonalar, dublikat yo'q).

**Xavfsizlik chegaralari.** Har bir servis tashqi kirishni `common/validation.py`
orqali tekshiradi; barcha endpointlar `common/rest.py` dagi global FastAPI xato
ishlovchilari bilan o'ralgan (xom stek izi hech qachon chiqmaydi — faqat ichki
log). Dashboard WebSocket'i `common/security.py:require_token` token talab qiladi
va brauzerga yuborilgan har bir yozuv `to_public_view` orqali minimallashtiriladi.
