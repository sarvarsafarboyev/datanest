"""
DataNest — Ehtiyoj xaritasi (Streamlit ilova, taxminsiz versiya)

    pip install -r requirements.txt
    python prepare.py
    streamlit run app.py
"""
import json
from pathlib import Path

import folium
import geopandas as gpd
import streamlit as st
from streamlit_folium import st_folium

DATA = Path(__file__).parent / "data" / "processed"
RANG = {"qizil": "#d73027", "sariq": "#fdae61", "yashil": "#1a9850"}

st.set_page_config(page_title="Ehtiyoj xaritasi — DataNest", layout="wide")


@st.cache_data
def load():
    t = gpd.read_file(DATA / "tumanlar_metrika.geojson")
    k = gpd.read_file(DATA / "bogchalar_toza.geojson")
    c = gpd.read_file(DATA / "nomzodlar.geojson")
    rep = json.loads((DATA / "hisobot.json").read_text(encoding="utf-8"))
    return t, k, c, rep


t, k, cand, rep = load()

# ---------------- Sidebar ----------------
st.sidebar.title("🪺 DataNest")
st.sidebar.caption("Har bir bolaga yaqin uya topamiz")
rejim = st.sidebar.radio("Holat", ["Bugun", "3 yildan keyin"], horizontal=True)
kelajak = rejim == "3 yildan keyin"
n_sites = st.sidebar.slider("Nechta joy tavsiya qilinsin?", 1, len(cand), min(5, len(cand)))
show_kg = st.sidebar.checkbox("Mavjud bog'chalar", True)
show_radius = st.sidebar.checkbox("1 km radius (oq dog'larni ko'rish)", True)
if kelajak:
    st.sidebar.info("0–2 yoshlilar 3 yildan keyin bog'cha yoshiga yetadi. "
                    "Signal = 0–2 yoshlilar / 3–5 yoshlilar (ikkalasi ham rasmiy, siat).")
else:
    st.sidebar.info("Oq dog' — eng yaqin bog'chadan 1 km dan uzoq hudud.")

# ---------------- Header ----------------
st.title("Ehtiyoj xaritasi: bog'chalar qayerda yetishmaydi?")
c1, c2, c3, c4 = st.columns(4)
c1.metric("Bog'chalar xaritada (OSM)", rep["toza"], f"-{rep['dublikat']} dublikat tozalandi", delta_color="off")
c2.metric("OSM to'liqligi (Toshkent sh.)", f"{rep['osm_toliqlik_foiz']}%",
          f"{rep['toshkent_shahri_osm']} / {rep['toshkent_shahri_rasmiy']} rasmiy", delta_color="off")
c3.metric("0–2 yoshlilar (3 yildan keyin keladi)", f"{int(t['yosh_0_2'].sum()):,}".replace(",", " "))
c4.metric("Talab o'sadigan tumanlar (signal > 1,1)", int((t["osish_signali"] > 1.1).sum()))

# ---------------- Map ----------------
holat_col = "holat_kelajak" if kelajak else "holat"
m = folium.Map(location=[41.31, 69.27], zoom_start=11, tiles="OpenStreetMap")
folium.GeoJson(
    t,
    style_function=lambda f: {"fillColor": RANG.get(f["properties"][holat_col], "#bdbdbd"),
                              "color": "#333", "weight": 1, "fillOpacity": 0.4},
    tooltip=folium.GeoJsonTooltip(
        fields=["nomi", "yosh_0_2", "yosh_3_5", "osish_signali", "bogcha_osm", "oq_dog_ulush"],
        aliases=["Tuman", "0–2 yosh (rasmiy)", "3–5 yosh (rasmiy)", "Signal 0–2/3–5",
                 "Bog'chalar (OSM)", "Oq dog' ulushi, %"]),
).add_to(m)

if show_kg:
    for _, r in k.iterrows():
        if show_radius:
            folium.Circle([r.geometry.y, r.geometry.x], radius=1000, color="#2b6cb0", weight=0,
                          fill=True, fill_opacity=0.12).add_to(m)
        folium.CircleMarker([r.geometry.y, r.geometry.x], radius=2, color="#2b6cb0", fill=True,
                            fill_opacity=0.9, tooltip=r.get("nom") or "Bog'cha").add_to(m)

top = cand.head(n_sites).reset_index(drop=True)
for i, r in top.iterrows():
    folium.Marker([r.geometry.y, r.geometry.x],
                  tooltip=f"#{i + 1} {r['nomi']}: eng yaqin bog'cha {r['eng_yaqin_m'] / 1000:.1f} km",
                  icon=folium.DivIcon(html=f"<div style='background:#111;color:#fff;border-radius:50%;"
                                           f"width:26px;height:26px;text-align:center;line-height:26px;"
                                           f"font-weight:700'>{i + 1}</div>")).add_to(m)

left, right = st.columns([3, 2])
with left:
    st_folium(m, height=640, use_container_width=True, returned_objects=[])
with right:
    st.subheader(f"Tavsiya: {len(top)} ta joy")
    st.caption("Tumanlar rasmiy o'sish signali bo'yicha tartiblangan; har bir tumanda — "
               "mavjud bog'chalardan eng uzoq nuqta.")
    tbl = top.assign(km=(top["eng_yaqin_m"] / 1000).round(1),
                     lat=top.geometry.y.round(5), lon=top.geometry.x.round(5))
    tbl.insert(0, "#", range(1, len(tbl) + 1))
    st.dataframe(tbl[["#", "nomi", "osish_signali", "km", "lat", "lon"]].rename(columns={
        "nomi": "Tuman", "osish_signali": "Signal", "km": "Eng yaqin bog'cha, km"}),
        hide_index=True, width="stretch")

    st.subheader("Tumanlar")
    sort_col = "osish_signali" if kelajak else "oq_dog_ulush"
    rt = t[["nomi", "yosh_0_2", "yosh_3_5", "osish_signali", "bogcha_osm", "oq_dog_ulush"]] \
        .sort_values(sort_col, ascending=False)
    st.dataframe(rt.rename(columns={"nomi": "Tuman", "yosh_0_2": "0–2", "yosh_3_5": "3–5",
                                    "osish_signali": "Signal", "bogcha_osm": "Bog'cha (OSM)",
                                    "oq_dog_ulush": "Oq dog', %"}),
                 hide_index=True, width="stretch")

with st.expander("Ma'lumot manbalari va usul (hammasi ochiq)"):
    st.markdown(f"""
- **Bolalar soni:** siat.stat.uz — 561 (0–2 yosh), 2838 (3–5 yosh); 2026-01-01 holatiga.
- **Bog'chalar joylashuvi:** OpenStreetMap, `amenity=kindergarten`; {rep['osm_xom']} xom obyekt →
  dublikatlar (50 m ichida, nomidagi raqami bir xil) tozalangandan keyin {rep['toza']} ta.
- **OSM to'liqligi:** Toshkent shahrida OSM'da {rep['toshkent_shahri_osm']} ta, rasmiy
  {rep['toshkent_shahri_rasmiy']} ta (Statqo'm, 2025 yakuni) — {rep['osm_toliqlik_foiz']}%.
  Shuning uchun oq dog' — "OSM'da bog'cha belgilanmagan hudud" ma'nosida; rasmiy koordinatalar
  ochilsa, avtomatik aniqlashadi.
- **Signal 0–2 / 3–5:** ikkala raqam ham rasmiy; > 1,1 — 3 yildan keyin talab o'sadi.
- **Bizning chegaralarimiz:** oq dog' ulushi < 10% yashil, 10–30% sariq, > 30% qizil.
- **Turar-joy filtri:** {"yoqilgan (OSM landuse=residential)" if rep.get("turarjoy_filtri") else "o'chirilgan"}.
- Masofa to'g'ri chiziq bo'yicha; piyoda yo'l tarmog'i — keyingi bosqich.
- Yangi Toshkent tumani hali alohida aholi statistikasiga ega emas — kiritilmagan.
""")
