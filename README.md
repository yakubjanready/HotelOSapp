# HotelOS

Real-time hotel management system built with Python 3.11. Services communicate
asynchronously through a custom, in-house TCP message broker (no external broker
library). A live WebSocket dashboard shows the whole operation in real time.

## Tavsif

HotelOS bir mehmonxonaning kundalik operatsiyalarini — bron qilish, qabul,
xonalarni tozalash, xona xizmati va texnik xizmatni — muvofiqlashtiradi va
hammasini real vaqtli web-panelda ko'rsatadi. Har bir servis mustaqil va faqat
broker orqali muloqot qiladi (servislar bir-birini to'g'ridan-to'g'ri chaqirmaydi).

## O'rnatish

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Ishga tushirish

Butun tizimni (broker + 4 servis + dashboard) bitta buyruq bilan ishga tushiring:

```bash
python run_all.py
```

Broker birinchi bo'lib ishga tushadi, so'ng servislar; har bir komponentning porti
konsolda chiqadi. To'xtatish uchun **Ctrl+C** — hamma narsa toza yopiladi.

Operatsiyalar paneli: <http://127.0.0.1:8000> (API tokenni kiriting, so'ng ulanadi).

| Komponent      | Port  |
|----------------|-------|
| Broker         | 9000  |
| Reception      | 9001  |
| Housekeeping   | 9002  |
| Room Service   | 9003  |
| Maintenance    | 9006  |
| Dashboard      | 8000  |

### Docker bilan ishga tushirish

Butun tizim Docker'da — har bir komponent (broker + 4 servis + dashboard)
alohida konteynerda, `docker-compose` bilan bog'langan holda ishlaydi:

```bash
docker compose up --build
```

Hammasi bitta `hotelos:latest` image'dan quriladi (har konteyner boshqa buyruq
bilan ishlaydi). Servislar brokerga `broker` xost nomi orqali ulanadi
(`HOTELOS_BROKER_HOST` env-o'zgaruvchisi) va faqat broker "healthy" bo'lgach
ishga tushadi. Panel xuddi shunday <http://127.0.0.1:8000> da ochiladi.

To'xtatish: `docker compose down`. Dockerlangan stack ustida testlarni ishga
tushirish ham mumkin (portlar xostga ochilgan):

```bash
docker compose up -d --build      # fonda ko'tarish
python tests/scenarios.py         # TS-01…TS-08 (8/8 PASS)
docker compose down               # to'xtatish
```

> Eslatma: broker manzili `common/constants.py` da `HOTELOS_BROKER_HOST`
> orqali sozlanadi (mahalliy ishda `127.0.0.1`, compose'da `broker`), serverlar
> esa `HOTELOS_BIND_HOST` (`0.0.0.0`) ga bog'lanadi.

## Arxitektura

Custom broker + 5 servis. Batafsil `CLAUDE.md` da. Qisqacha: har bir servis
`common/broker_client.py` orqali brokerga ulanadi, hodisalarni nashr etadi va
obuna bo'ladi. Tashqi aktyorlar servislar bilan REST orqali, panel esa WebSocket
orqali muloqot qiladi.

## Testlar

Tizim ishga tushgandan so'ng (`python run_all.py`), boshqa terminalda TS-01…TS-08
qabul stsenariylarini avtomatik haydovchini ishga tushiring:

```bash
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
