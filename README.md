# DataNest — Ehtiyoj xaritasi

Toshkent shahri (12 tuman) va Toshkent tumani bo'yicha bog'chalar xaritasi:
bugungi oq dog'lar, 3 yildan keyingi talab signali va yangi bog'cha uchun tavsiya qilingan joylar.
Faqat rasmiy statistika va OpenStreetMap o'lchovlari ishlatiladi, taxminlar yo'q.

## Ishga tushirish

```bash
pip install -r requirements.txt
python prepare.py        # data/ papkasini tayyorlaydi
streamlit run app.py     # brauzerda ochiladi
```

## Tuzilma

```
datanest/
├── app.py                 # Streamlit ilova
├── prepare.py             # ma'lumotlarni tayyorlash
├── requirements.txt
├── data/
│   ├── raw/               # kirish ma'lumotlari
│   │   ├── hududlar.csv       # bolalar soni (siat)
│   │   ├── manbalar.csv       # manbalar, sanalar, sha256
│   │   ├── bogchalar.geojson  # OSM amenity=kindergarten
│   │   ├── tumanlar.geojson   # OSM admin_level=6
│   │   └── turarjoy.geojson   # OSM landuse=residential (ixtiyoriy)
│   ├── analysis/          # mustaqil tekshiruv (tahlil_tumanlar.csv)
│   └── processed/         # prepare.py natijasi (gitga kirmaydi)
└── scripts/               # OSM yuklash/konvertatsiya skriptlari
```

## Jamoa
DataNest — Sarvar Safarboyev, Diyorbek, Abdukamol (TATU, Dasturiy injiniring)

## Ma'lumot manbalari va litsenziyalar
- siat.stat.uz: 561 (0–2 yosh), 2838 (3–5 yosh), 2026-01-01
- OpenStreetMap: bog'chalar, tuman chegaralari, turar-joy hududlari
- Statistika qo'mitasi press-relizi (2025 yakuni): Toshkent shahrida 1 350 ta bog'cha — OSM to'liqligini tekshirish uchun

## Usul
- **Oq dog'** — eng yaqin bog'chadan 1 km dan uzoq nuqta (200 m to'r). Chegaralar: <10% yashil, 10–30% sariq, >30% qizil.
- **3 yildan keyin signali** = 0–2 yoshlilar / 3–5 yoshlilar (ikkalasi rasmiy). >1,1 — talab o'sadi.
- **Tavsiya** — tumanlar signal bo'yicha tartiblanadi; har bir tumanda mavjud bog'chalardan eng uzoq (turar-joy) nuqta.
- OSM dublikatlari: 50 m ichida va nomidagi raqami bir xil obyektlar birlashtiriladi.
- Masofa to'g'ri chiziq bo'yicha; piyoda yo'l tarmog'i — keyingi bosqich.

## Tekshiruvlar
- `python prepare.py` kirish fayllarining sha256 xeshini `data/raw/checksums.json` bilan solishtiradi.
- `python scripts/verify_sources.py` rasmiy siat fayllarini manbasidan qayta yuklab, `manbalar.csv` dagi xesh bilan solishtiradi.

## Litsenziya va atribusiya
Xarita ma'lumotlari © OpenStreetMap contributors, [ODbL](https://www.openstreetmap.org/copyright).
Statistika: O'zbekiston Respublikasi Milliy statistika qo'mitasi, siat.stat.uz.
