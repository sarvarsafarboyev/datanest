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

## Ma'lumot sifati

2026-12-19 holatiga qo'lda tekshirildi: Yandex/Google xarita va sun'iy yo'ldosh rasmlari bo'yicha.

**OSM to'liqligi.** Toshkent shahrida OSM'da 471 ta bog'cha bor, rasmiy son esa 1 350 ta (Statqo'm, 2025 yakuni). Demak OSM rasmiy sonning **34,9%** ini qamraydi. Shuning uchun "oq dog'" deganda bog'cha yo'q hudud emas, *OSM'da bog'cha belgilanmagan hudud* tushuniladi. Toshkent tumanida OSM'da atigi 4 ta bog'cha bor, shuning uchun bu tuman uchun tavsiya berilmaydi.

**Tozalash.** OSM'dan 534 ta xom obyekt olindi, ulardan 488 tasi qamrov hududi ichida. Dublikatlar birlashtirilgach **475 ta** qoldi (13 ta dublikat).

**Bog'cha nuqtalari to'g'rimi.** Tasodifiy 10 ta nuqta tanlandi (`random_state=19`) va xaritada tekshirildi: **10/10 haqiqatan bog'cha**.

**Dublikatlar to'g'ri birlashtirilganmi.** Bir-biridan 50 m ichidagi barcha 15 juft xaritada tekshirildi:
- **13 tasi bitta bog'cha** bo'lib chiqdi. Odatda bir xil bog'cha ikki xil ko'rinishda kiritilgan: nuqta va bino konturi, yoki nomli obyekt va nomsiz bino.
- **2 tasi alohida bog'chalar:** 423-son bilan `way/140512674`, hamda 575-son bilan `way/1198042179`. Bu ikki nomsiz bino aslida qo'shni bog'chalarga (395-son va 574-son) tegishli.
- `prepare.py` dagi dedup natijasi qo'lda tekshiruv bilan **15/15 mos**.
- Ma'lum kamchilik: ba'zi juftlarda nomli obyekt o'rniga nomsiz obyekt qolgan ("№389", "412-chi"). Bog'chalar soni bunga bog'liq emas, faqat xaritadagi tooltip'da nom chiqmaydi.

**Tavsiya nuqtalari turar-joydami.** Ilovadagi 11 ta tavsiya nuqtasi sun'iy yo'ldosh rasmida tekshirildi: **7 tasi turar-joyda**, 4 tasi shubhali:

| Tuman | Koordinata | Joyida nima bor |
|---|---|---|
| Olmazor | 41.39154, 69.23073 | temir yo'l |
| Uchtepa | 41.26740, 69.12285 | ko'l o'rtasidagi quruqlikdagi uy |
| Chilonzor | 41.23672, 69.16575 | yo'l |
| Yakkasaroy | 41.29782, 69.24712 | kichik yo'l |

Sababi: nuqta OSM'dagi turar-joy (`landuse=residential`) poligoni ichida turibdi, lekin bu poligonlar yo'llar va temir yo'llarni ham o'z ichiga oladi. Shuning uchun tavsiya aniq bino manzili emas, **qidiruv hududining markazi** deb tushunilishi kerak.

**Childcare.** OSM'dagi `amenity=childcare` obyektlari (2 ta) `data/raw/childcare.geojson` faylida alohida saqlanadi va hisob-kitobga kirmaydi. Ikkalasi xaritada tekshirildi:
- "Chicco" (`node/4974767724`): bolalar mebeli do'koni, OSM'da xato teglangan.
- "Color baby house" (`node/11807153406`): bolalar bog'chasi, lekin OSM'da `amenity=kindergarten` emas, `childcare` deb belgilangan.

## Tekshiruvlar
- `python prepare.py` kirish fayllarining sha256 xeshini `data/raw/checksums.json` bilan solishtiradi.
- `python scripts/verify_sources.py` rasmiy siat fayllarini manbasidan qayta yuklab, `manbalar.csv` dagi xesh bilan solishtiradi.

## Litsenziya va atribusiya
Xarita ma'lumotlari © OpenStreetMap contributors, [ODbL](https://www.openstreetmap.org/copyright).
Statistika: O'zbekiston Respublikasi Milliy statistika qo'mitasi, siat.stat.uz.
