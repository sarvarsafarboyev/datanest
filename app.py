"""
DataNest — Ehtiyoj xaritasi (Streamlit ilova)

Bitta sahifa, 6 ta qadam — demoda chapdan o'ngga o'tib tushuntiriladi:
  1. Muammo  2. Bugun  3. 3 yildan keyin  4. Qayerga qurish  5. Manzil tahlili  6. Manbalar

    pip install -r requirements.txt
    streamlit run app.py      (data/processed/ bo'lmasa, prepare.py avtomatik ishga tushadi)
"""
import json
import math
import subprocess
import sys
from pathlib import Path

import folium
import geopandas as gpd
import pandas as pd
import streamlit as st
from shapely.geometry import Point
from streamlit_folium import st_folium

DATA = Path(__file__).parent / "data" / "processed"
RANG = {"qizil": "#d73027", "sariq": "#fdae61", "yashil": "#1a9850", "kulrang": "#bdbdbd"}
OSM_ATTR = "© OpenStreetMap contributors, ODbL"

st.set_page_config(page_title="Ehtiyoj xaritasi — DataNest", layout="wide")

# data/processed/ bo'sh bo'lsa (masalan, bulutga yangi joylanganda) — prepare.py avtomatik ishga tushadi
if not (DATA / "hisobot.json").exists():
    with st.spinner("Ma'lumotlar birinchi marta tayyorlanmoqda..."):
        res = subprocess.run([sys.executable, str(Path(__file__).parent / "prepare.py")],
                             capture_output=True, text=True)
    if res.returncode != 0:
        st.error("prepare.py xatosi:\n\n" + res.stderr[-2000:])
        st.stop()


@st.cache_data
def load():
    t = gpd.read_file(DATA / "tumanlar_metrika.geojson")
    k = gpd.read_file(DATA / "bogchalar_toza.geojson")
    c = gpd.read_file(DATA / "nomzodlar.geojson")
    rep = json.loads((DATA / "hisobot.json").read_text(encoding="utf-8"))
    return t, k, c, rep


t, k, cand, rep = load()


def fmt(n):
    return f"{int(n):,}".replace(",", " ")


def base_map():
    return folium.Map(location=[41.31, 69.27], zoom_start=11, tiles="OpenStreetMap", attr=OSM_ATTR)


def add_districts(m, color_col, fields, aliases):
    folium.GeoJson(
        t,
        style_function=lambda f: {"fillColor": RANG.get(f["properties"][color_col], "#bdbdbd"),
                                  "color": "#333", "weight": 1, "fillOpacity": 0.4},
        tooltip=folium.GeoJsonTooltip(fields=fields, aliases=aliases),
    ).add_to(m)


TUR_RANG = {"davlat": "#2f855a", "nodavlat": "#805ad5", "noma'lum": "#2b6cb0"}
TUR_LEGEND = [(TUR_RANG["davlat"], "davlat bog'chasi"), (TUR_RANG["nodavlat"], "nodavlat bog'chasi"),
              (TUR_RANG["noma'lum"], "turi noma'lum (OSM)")]


def add_kindergartens(m, radius):
    for _, r in k.iterrows():
        if radius:
            folium.Circle([r.geometry.y, r.geometry.x], radius=1000, color="#2b6cb0", weight=0,
                          fill=True, fill_opacity=0.12).add_to(m)
        tur = r.get("turi") or "noma'lum"
        col = TUR_RANG.get(tur, TUR_RANG["noma'lum"])
        manba = "rasmiy ro'yxat" if r.get("manba") == "rasmiy" else "OSM"
        folium.CircleMarker([r.geometry.y, r.geometry.x], radius=2.5, color=col, fill=True, fill_opacity=0.9,
                            tooltip=f"{r.get('nom') or 'Nomsiz bog`cha'} · {tur} · {manba}").add_to(m)


def legend(items):
    st.markdown(" &nbsp; ".join(f"<span style='background:{c};padding:2px 10px;border-radius:4px'>&nbsp;</span> {t_}"
                                for c, t_ in items), unsafe_allow_html=True)


def haversine_m(lat1, lon1, lat2, lon2):
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


# ---------------- Sarlavha ----------------
st.title("🪺 Ehtiyoj xaritasi")
st.caption("DataNest · Toshkent shahri (12 tuman) va Toshkent tumani · UzStat statistikasi, data.egov.uz rasmiy bog'chalar ro'yxati va OpenStreetMap")

tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs(
    ["1. Muammo", "2. Bugun", "3. 3 yildan keyin", "4. Qayerga qurish", "5. Manzil tahlili", "6. Manbalar va usul"])

# ---------------- 1. Muammo ----------------
with tab1:
    st.header("Bog'cha qayerga qurilishi kerak — hozir buni aniq ko'rsatadigan ochiq vosita yo'q")
    c1, c2, c3 = st.columns(3)
    c1.metric("Bog'chaga navbatdagi bolalar (respublika)", "~1,7 mln", help="Hisob palatasi xulosasi")
    c2.metric("Toshkent shahridagi bog'chalar (2025 yakuni)", "1 350", help="Statistika qo'mitasi press-relizi")
    c3.metric("Ulardan xaritada (rasmiy ro'yxat + OSM)", f"{rep['toshkent_shahri_osm']} ta · {rep['osm_toliqlik_foiz']}%")
    c4, c5, c6 = st.columns(3)
    c4.metric("0–2 yoshli bolalar (13 tuman)", fmt(t["yosh_0_2"].sum()), help="siat 561, 2026-01-01")
    c5.metric("3–5 yoshli bolalar (13 tuman)", fmt(t["yosh_3_5"].sum()), help="siat 2838, 2026-01-01")
    c6.metric("Talab o'sadigan tumanlar (signal > 1,1)", int((t["osish_signali"] > 1.1).sum()))
    st.markdown("""
**Ilova uchta savolga javob beradi:**
1. **Bugun** qayerda 1 km ichida bog'cha yo'q? → *2-qadam*
2. **3 yildan keyin** talab qayerda o'sadi? → *3-qadam*
3. Yangi bog'chani **qayerga** qurish kerak? → *4-qadam*

Tadbirkor uchun esa istalgan manzil bo'yicha hisobot → *5-qadam*.
""")

# ---------------- 2. Bugun ----------------
with tab2:
    st.header("Bugun: eng yaqin bog'chadan 1 km dan uzoq hududlar (oq dog'lar)")
    left, right = st.columns([3, 2])
    with left:
        radius = st.checkbox("1 km doiralarni ko'rsatish", True, key="r2")
        m = base_map()
        add_districts(m, "holat", ["nomi", "bogcha_osm", "oq_dog_ulush"],
                      ["Tuman", "Bog'chalar (OSM)", "Oq dog' ulushi, %"])
        add_kindergartens(m, radius)
        st_folium(m, height=560, use_container_width=True, returned_objects=[], key="map2")
        legend([(RANG["yashil"], "oq dog' < 10%"), (RANG["sariq"], "10–30%"), (RANG["qizil"], "> 30%"),
                (RANG["kulrang"], "ma'lumot yetarli emas")] + TUR_LEGEND)
    with right:
        st.markdown("""
**Qanday hisoblanadi**
- Tumanlar 200 m katakchalarga bo'linadi.
- Har bir katakdan eng yaqin bog'chagacha masofa o'lchanadi.
- 1 km dan uzoq katak — **oq dog'**.
- Tuman rangi = oq dog' katakchalari ulushi.
""")
        if rep.get("osm_ishonchsiz_tumanlar"):
            st.warning("Xaritada bog'chalar yetarli emas: " + ", ".join(rep["osm_ishonchsiz_tumanlar"])
                       + ". Bu tuman kulrang — bugungi holatni xarita bo'yicha baholab bo'lmaydi.")
        rt = t[["nomi", "bogcha_osm", "oq_dog_ulush"]].sort_values("oq_dog_ulush", ascending=False)
        st.dataframe(rt.rename(columns={"nomi": "Tuman", "bogcha_osm": "Bog'cha (xaritada)", "oq_dog_ulush": "Oq dog', %"}),
                     hide_index=True, width="stretch")
        if "bogcha_davlat" in t:
            st.markdown("**Davlat va nodavlat bog'chalar** (rasmiy ro'yxat bo'yicha)")
            tt = t[["nomi", "bogcha_davlat", "bogcha_nodavlat", "davlat_ulush_foiz", "yosh_3_5", "bola_3_5_per_davlat"]]
            st.dataframe(tt.sort_values("bola_3_5_per_davlat", ascending=False).rename(columns={
                "nomi": "Tuman", "bogcha_davlat": "Davlat", "bogcha_nodavlat": "Nodavlat",
                "davlat_ulush_foiz": "Davlat ulushi, %", "yosh_3_5": "3–5 yoshli bolalar",
                "bola_3_5_per_davlat": "3–5 yoshli bola / 1 davlat bog'chasi"}), hide_index=True, width="stretch")
            st.caption("Rasmiy ro'yxat Toshkent shahridagi bog'chalarning bir qismini qamraydi; nisbat ro'yxatdagi "
                       "davlat bog'chalari bo'yicha. Yuqori qiymat — davlat bog'chasiga bosim katta.")

# ---------------- 3. 3 yildan keyin ----------------
with tab3:
    st.header("3 yildan keyin: bugungi 0–2 yoshlilar bog'cha yoshiga yetadi")
    left, right = st.columns([3, 2])
    with left:
        m = base_map()
        add_districts(m, "holat_kelajak", ["nomi", "yosh_0_2", "yosh_3_5", "osish_signali"],
                      ["Tuman", "0–2 yosh (rasmiy)", "3–5 yosh (rasmiy)", "Signal 0–2 / 3–5"])
        st_folium(m, height=560, use_container_width=True, returned_objects=[], key="map3")
        legend([(RANG["yashil"], "signal < 0,9 (talab kamayadi)"), (RANG["sariq"], "0,9–1,1 (barqaror)"),
                (RANG["qizil"], "> 1,1 (talab o'sadi)")])
    with right:
        st.markdown("""
**Qanday hisoblanadi**

`signal = 0–2 yoshlilar / 3–5 yoshlilar`

Ikkala raqam ham rasmiy (siat). Signal 1,40 — kichik bolalar hozirgi bog'cha yoshidagilardan 40% ko'p:
bir necha yildan keyin bog'chaga talab o'sadi. Migratsiya hisobga olinmaydi — shuning uchun **bashorat emas, signal**.
""")
        rt = t[["nomi", "yosh_0_2", "yosh_3_5", "osish_signali"]].sort_values("osish_signali", ascending=False)
        st.dataframe(rt.rename(columns={"nomi": "Tuman", "yosh_0_2": "0–2", "yosh_3_5": "3–5",
                                        "osish_signali": "Signal"}), hide_index=True, width="stretch")

# ---------------- 4. Qayerga qurish ----------------
with tab4:
    st.header("Qayerga qurish: talab o'sadigan tumanda bog'chadan eng uzoq turar-joy nuqtasi")
    left, right = st.columns([3, 2])
    with left:
        n_sites = st.slider("Nechta joy tavsiya qilinsin?", 1, max(len(cand), 2), min(5, max(len(cand), 1)))
        top = cand.head(n_sites).reset_index(drop=True)
        m = base_map()
        add_districts(m, "holat_kelajak", ["nomi", "osish_signali"], ["Tuman", "Signal 0–2 / 3–5"])
        add_kindergartens(m, False)
        for i, r in top.iterrows():
            folium.Marker([r.geometry.y, r.geometry.x],
                          tooltip=f"#{i + 1} {r['nomi']}: eng yaqin bog'cha {r['eng_yaqin_m'] / 1000:.1f} km",
                          icon=folium.DivIcon(html=f"<div style='background:#111;color:#fff;border-radius:50%;"
                                                   f"width:26px;height:26px;text-align:center;line-height:26px;"
                                                   f"font-weight:700'>{i + 1}</div>")).add_to(m)
        st_folium(m, height=560, use_container_width=True, returned_objects=[], key="map4")
    with right:
        st.markdown("""
**Qanday tanlanadi**
1. Tumanlar rasmiy signal bo'yicha tartiblanadi.
2. Har tumanda bog'chadan **eng uzoq turar-joy** nuqtasi olinadi.
3. U ham 1 km ichida bo'lsa — tumanda oq dog' yo'q, tavsiya berilmaydi.
4. Bog'chalar ma'lumoti yetarli bo'lmagan tumanga tavsiya berilmaydi.

*"Necha bola qamrab olinadi" demaymiz: bolalarning tuman ichidagi joylashuvi rasmiy e'lon qilinmagan.*
""")
        tbl = top.assign(km=(top["eng_yaqin_m"] / 1000).round(1), lat=top.geometry.y.round(5),
                         lon=top.geometry.x.round(5))
        tbl.insert(0, "#", range(1, len(tbl) + 1))
        cols = ["#", "nomi", "osish_signali", "km", "lat", "lon"] + (["tekshiruv"] if "tekshiruv" in tbl else [])
        st.dataframe(tbl[cols].rename(columns={
            "nomi": "Tuman", "osish_signali": "Signal", "km": "Eng yaqin bog'cha, km", "tekshiruv": "Joyida tekshiruv"}),
            hide_index=True, width="stretch")
        if rep.get("oq_dogsiz_tumanlar"):
            st.caption("Oq dog' yo'q (hamma joyda 1 km ichida bog'cha bor): " + ", ".join(rep["oq_dogsiz_tumanlar"]))
        if rep.get("birlashtirilgan_nomzodlar"):
            st.caption("Bir-biridan 1 km ichidagi nuqtalar bitta joy deb olindi: " + "; ".join(rep["birlashtirilgan_nomzodlar"]))
        if rep.get("tekshiruv_rad_etilgan"):
            st.caption("Sun'iy yo'ldosh rasmida tekshirilib rad etilgan nuqtalar (keyingi eng uzoq nuqta olindi): " + "; ".join(rep["tekshiruv_rad_etilgan"]))
        if rep.get("osm_ishonchsiz_tumanlar"):
            st.caption("Bog'chalar ma'lumoti yetarli emas, tavsiya berilmadi: " + ", ".join(rep["osm_ishonchsiz_tumanlar"]))

# ---------------- 5. Manzil tahlili ----------------
with tab5:
    st.header("Manzil tahlili: xaritada nuqtani bosing")
    st.caption("Bog'cha ochmoqchi bo'lgan tadbirkor uchun hisobot namunasi.")
    left, right = st.columns([3, 2])
    with left:
        m = base_map()
        add_districts(m, "holat_kelajak", ["nomi"], ["Tuman"])
        add_kindergartens(m, True)
        out = st_folium(m, height=560, use_container_width=True, returned_objects=["last_clicked"], key="map5")
    with right:
        click = (out or {}).get("last_clicked")
        if not click:
            st.info("Chapdagi xaritada bog'cha ochmoqchi bo'lgan joyni bosing.")
        else:
            lat, lon = click["lat"], click["lng"]
            hit = t[t.contains(Point(lon, lat))]
            if hit.empty:
                st.warning("Bu nuqta tahlil qilinadigan 13 ta tumandan tashqarida.")
            else:
                d = hit.iloc[0]
                dist = sorted((haversine_m(lat, lon, r.geometry.y, r.geometry.x), r.get("nom") or "Nomsiz bog'cha")
                              for _, r in k.iterrows())
                within = [x for x in dist if x[0] <= 1000]
                tur_soni = {}
                for _, r in k.iterrows():
                    if haversine_m(lat, lon, r.geometry.y, r.geometry.x) <= 1000:
                        tr = r.get("turi") or "noma'lum"
                        tur_soni[tr] = tur_soni.get(tr, 0) + 1
                davlat_d = [haversine_m(lat, lon, r.geometry.y, r.geometry.x) for _, r in k.iterrows() if r.get("turi") == "davlat"]
                st.subheader(f"{lat:.5f}, {lon:.5f}")
                a1, a2 = st.columns(2)
                a1.metric("Tuman", d["nomi"])
                a2.metric("Tuman signali (0–2 / 3–5)", d["osish_signali"])
                a3, a4 = st.columns(2)
                a3.metric("1 km ichida bog'chalar", len(within))
                a4.metric("Eng yaqin bog'cha", f"{dist[0][0] / 1000:.2f} km" if dist else "—")
                b1, b2, b3 = st.columns(3)
                b1.metric("shundan davlat", tur_soni.get("davlat", 0))
                b2.metric("nodavlat", tur_soni.get("nodavlat", 0))
                b3.metric("turi noma'lum", tur_soni.get("noma'lum", 0))
                st.caption(f"Eng yaqin davlat bog'chasi: {min(davlat_d) / 1000:.2f} km" if davlat_d else "")
                if not bool(d.get("osm_ishonchli", True)):
                    st.warning("Bu tumanda Xaritada bog'chalar yetarli emas — masofalar ishonchsiz.")
                if within:
                    st.caption("1 km ichidagi bog'chalar: " + "; ".join(f"{n} ({m_:.0f} m)" for m_, n in within[:10]))
                report = pd.DataFrame([{
                    "lat": round(lat, 5), "lon": round(lon, 5), "tuman": d["nomi"], "soato": d["soato"],
                    "bogchalar_1km": len(within), "davlat_1km": tur_soni.get("davlat", 0),
                    "nodavlat_1km": tur_soni.get("nodavlat", 0), "turi_nomalum_1km": tur_soni.get("noma'lum", 0),
                    "eng_yaqin_davlat_bogcha_m": round(min(davlat_d)) if davlat_d else None,
                    "eng_yaqin_bogcha_m": round(dist[0][0]) if dist else None,
                    "eng_yaqin_bogcha_nomi": dist[0][1] if dist else None,
                    "tuman_yosh_0_2": d["yosh_0_2"], "tuman_yosh_3_5": d["yosh_3_5"],
                    "tuman_signali": d["osish_signali"], "tuman_oq_dog_foiz": d["oq_dog_ulush"],
                    "osm_toliqligi_foiz_toshkent_sh": rep["osm_toliqlik_foiz"],
                    "manbalar": "siat 561, 2838 (2026-01-01); " + OSM_ATTR,
                }])
                st.download_button("Hisobotni yuklab olish (CSV)", report.to_csv(index=False).encode("utf-8-sig"),
                                   file_name=f"manzil_tahlili_{lat:.4f}_{lon:.4f}.csv", mime="text/csv")

# ---------------- 6. Manbalar va usul ----------------
with tab6:
    st.header("Manbalar va usul — hammasi ochiq, taxmin yo'q")
    ochiq_path = DATA / "bogchalar_ochiq.csv"
    if ochiq_path.exists():
        st.subheader("Ochiq ma'lumotni tuzatib qaytaramiz")
        st.markdown(f"""
Rasmiy ro'yxatning **{rep.get('rasmiy_xom', '—')}** yozuvidan **{rep.get('rasmiy_koordinata_almashgan', 0)}** tasida kenglik va uzunlik almashgan edi —
tuzatildi. OSM bilan birlashtirildi, dublikatlar olib tashlandi: **{rep.get('ochiq_fayl_qatorlar', '—')}** ta bog'cha, nomi, turi, manbasi va
koordinatasi bilan. Litsenziya: ODbL (OpenStreetMap qismi tufayli) — manbalarni ko'rsatgan holda erkin foydalaning.
""")
        oc = ochiq_path.read_bytes()
        st.download_button("Tozalangan bog'chalar ro'yxati (CSV)", oc, file_name="toshkent_bogchalar_tozalangan.csv",
                           mime="text/csv")
        st.download_button("Xarita uchun (GeoJSON)", (DATA / "bogchalar_toza.geojson").read_bytes(),
                           file_name="toshkent_bogchalar_tozalangan.geojson", mime="application/geo+json")
        st.divider()
    st.markdown(f"""
| Nima | Manba | Sana |
|---|---|---|
| 0–2 va 3–5 yoshli bolalar | siat.stat.uz: 561, 2838 | 2026-01-01 |
| Toshkent shahridagi bog'chalar (1 350, shundan 105 oilaviy) | Statqo'm press-relizi "Maktabgacha ta'lim", 2-sahifa | 2025 yakuni |
| Navbatdagi bolalar (~1,7 mln) | Hisob palatasi xulosasi | 2026 |
| Bog'chalar ro'yxati va koordinatalari | data.egov.uz, Maktabgacha ta'lim agentligi: 1-017-0006 (davlat), 1-017-0007 (nodavlat) | portal sanasi |
| Ro'yxatda yo'q bog'chalar, tuman chegaralari, turar-joy | OpenStreetMap ({OSM_ATTR}) | yuklangan sana |

**Ma'lumotni tozalash:** {rep['osm_xom']} xom OSM obyekti → qamrov ichida {rep['qamrov_ichida_xom']} →
dublikatlar (50 m ichida, raqami bir xil yoki nomsiz) tozalangach {rep['toza']} ta.
Rasmiy ro'yxat: {rep.get('rasmiy_xom', '—')} yozuv, shundan {rep.get('rasmiy_koordinata_almashgan', 0)} tasida kenglik/uzunlik almashgan (tuzatildi),
{rep.get('rasmiy_koordinatasi_yaroqsiz', 0)} tasi yaroqsiz koordinata; qamrovda {rep.get('rasmiy_qamrovda', '—')} ta.
OSM'dan faqat rasmiy nuqtadan 100 m dan uzoqdagilar qo'shildi: {rep.get('osm_qoshimcha', '—')} ta. **Xaritada jami: {rep.get('jami_bogcha', rep['toza'])}**.

**OSM to'liqligi:** Toshkent shahrida {rep['toshkent_shahri_osm']} / {rep['toshkent_shahri_rasmiy']} = **{rep['osm_toliqlik_foiz']}%**.
Oq dog' — "OSM'da bog'cha belgilanmagan hudud" ma'nosida.

**Xaritada yo'q bog'chalar kimlar:** data.egov.uz ro'yxati 2024 yilga tegishli. Toshkent shahrida 2024 yakunida 1 047 ta,
2025 yakunida 1 350 ta bog'cha bo'lgan (Statqo'm) — 303 tasi 2025 yilda ochilgan va 2024 ro'yxatida bo'lishi mumkin emas.
Respublika bo'yicha rasmiy ro'yxatda 6 780 ta davlat bog'chasi bor, Hisob palatasi bo'yicha jami 7 225 ta — davlat ro'yxati ~94% to'liq.
Demak, yetishmayotganlar asosan nodavlat va oilaviy bog'chalar.

| Xulosa | Ishonchliligi |
|---|---|
| Talab qayerda o'sadi (signal) | to'liq — UzStat, hamma tuman |
| Davlat bog'chasiga bosim | deyarli to'liq — davlat ro'yxati ~94% |
| "Bog'cha yetarli" (yashil) | ishonchli — yangi bog'cha masofani faqat qisqartiradi |
| "Bog'cha yo'q" (oq dog', tavsiya) | joyida tekshiriladi — yangi nodavlat bog'cha bo'lishi mumkin |

**OSM ishonchliligi:** {rep.get('osm_mezon', '')}. Bundan oshgan tuman kulrang, tavsiya berilmaydi.

**Bizning chegaralarimiz:** oq dog' ulushi < 10% yashil, 10–30% sariq, > 30% qizil; signal < 0,9 yashil, 0,9–1,1 sariq, > 1,1 qizil.

**Turar-joy filtri:** {"yoqilgan (OSM landuse=residential)" if rep.get("turarjoy_filtri") else "o'chirilgan"}.

**Yaxlitlik:** kirish fayllarining sha256 xeshlari tekshiriladi; o'zgargan fayllar: {", ".join(rep.get("ozgargan_fayllar", [])) or "yo'q"}.

**Cheklovlar:** masofa to'g'ri chiziq bo'yicha (piyoda yo'l — keyingi bosqich); Yangi Toshkent tumani statistikasi alohida e'lon qilinmagan;
tumanlar bo'yicha o'rinlar soni ochiq manbalarda yo'q (siat 1420 faqat viloyat darajasida).
""")

st.divider()
st.caption("Xarita ma'lumotlari © OpenStreetMap contributors, ODbL (openstreetmap.org/copyright). "
           "Statistika: O'zbekiston Respublikasi Milliy statistika qo'mitasi (siat.stat.uz). Bog'chalar ro'yxati: Maktabgacha ta'lim agentligi, data.egov.uz.")
