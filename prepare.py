"""
DataNest — Ehtiyoj xaritasi: ma'lumotlarni tayyorlash (TAXMINSIZ versiya).

Faqat rasmiy statistika (siat) + OpenStreetMap o'lchovlari ishlatiladi.
Tumanlarga o'rinlar taqsimlanmaydi, 3–6 yosh hisoblanmaydi.

Kirish (data/raw/ papkasida):
  hududlar.csv          — SOATO bo'yicha bolalar soni (rasmiy)
  bogchalar.geojson     — OSM amenity=kindergarten
  tumanlar.geojson      — OSM boundary=administrative, admin_level=6
  turarjoy.geojson      — (ixtiyoriy) OSM landuse=residential; bo'lsa, oq dog'lar
                          va Top-N faqat turar-joy hududlarida hisoblanadi

Chiqish (data/processed/):
  tumanlar_metrika.geojson, bogchalar_toza.geojson, nomzodlar.geojson, hisobot.json

Ishga tushirish:  python prepare.py
"""
import json
import re
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import Point

BASE = Path(__file__).parent
RAW = BASE / "data" / "raw"
OUT = BASE / "data" / "processed"
OUT.mkdir(parents=True, exist_ok=True)
METRIC_CRS = "EPSG:32642"  # UTM 42N — metrda hisoblash
DEDUP_M = 50               # dublikat masofasi
RADIUS_M = 1000            # piyoda yetish radiusi
GRID_M = 200               # nomzod nuqtalar to'ri
RASMIY_BOGCHA_TOSHKENT = 1350  # Statqo'm press-relizi, 2025-yil yakuni (Toshkent shahri)

SOATO_KEYS = {
    1726262: ["uchtepa", "учтеп"],
    1726264: ["bektemir", "бектемир"],
    1726266: ["yunusobod", "yunusabad", "юнусабад", "юнусобод"],
    1726269: ["mirzo ulug", "mirzo-ulug", "ulugbek", "улугбек"],
    1726273: ["mirobod", "mirabad", "мирабад", "миробод"],
    1726277: ["shayxontoxur", "shayxontohur", "shaykhantakhur", "шайхантахур", "шайхонтохур"],
    1726280: ["olmazor", "almazar", "алмазар", "олмазор"],
    1726283: ["sirg", "sergeli", "сергел", "сирғ"],
    1726287: ["yakkasaroy", "yakkasaray", "яккасарай", "яккасарой"],
    1726290: ["yashnobod", "yashnabad", "яшнабад", "яшнобод"],
    1726292: ["yangihayot", "yangikhayot", "янгихаёт", "янгиҳаёт"],
    1726294: ["chilonzor", "chilanzar", "чиланзар", "чилонзор"],
    1727265: ["toshkent tumani", "tashkent district", "ташкентский район", "тошкент тумани"],
}
EXCLUDE = ["yangi toshkent", "yangi-toshkent", "new tashkent", "новый ташкент", "янги тошкент"]


def match_soato(row):
    text = " ".join(str(row.get(c, "")) for c in ["name", "name:uz", "name:ru", "name:en", "official_name"]).lower()
    text = text.replace("‘", "'").replace("’", "'").replace("ʻ", "'").replace("`", "'")
    if any(e in text for e in EXCLUDE):
        return None
    for soato, keys in SOATO_KEYS.items():
        if any(k in text for k in keys):
            return soato
    return None


def extract_number(name):
    if not isinstance(name, str):
        return None
    m = re.search(r"(\d{1,4})", name)
    return m.group(1) if m else None


def dedup(g):
    keep, removed = [], set()
    sindex = g.sindex
    for i, row in g.iterrows():
        if i in removed:
            continue
        keep.append(i)
        for j in g.index[sindex.query(row.geometry.buffer(DEDUP_M), predicate="intersects")]:
            if j == i or j in removed:
                continue
            a, b = row["raqam"], g.at[j, "raqam"]
            if a is None or b is None or a == b:
                removed.add(j)
    return g.loc[keep].copy()


def main():
    hud = pd.read_csv(RAW / "hududlar.csv")
    stats = {}

    # --- Tumanlar ---
    t = gpd.read_file(RAW / "tumanlar.geojson")
    t = t[t.geom_type.isin(["Polygon", "MultiPolygon"])].copy()
    t["soato"] = t.apply(match_soato, axis=1)
    t = t[t["soato"].notna()].copy()
    t["soato"] = t["soato"].astype(int)
    t = t.dissolve(by="soato", as_index=False)[["soato", "geometry"]].to_crs(METRIC_CRS)
    stats["chegarasi_topilmagan_soato"] = sorted(set(SOATO_KEYS) - set(t["soato"]))

    # --- Bog'chalar ---
    g = gpd.read_file(RAW / "bogchalar.geojson")
    stats["osm_xom"] = len(g)
    g = g[g.geometry.notna()].to_crs(METRIC_CRS)
    g["geometry"] = g.geometry.centroid
    g["nom"] = g["name"] if "name" in g else None
    g["raqam"] = g["nom"].apply(extract_number)
    g = gpd.sjoin(g, t, how="inner", predicate="within").drop(columns="index_right")
    stats["qamrov_ichida_xom"] = len(g)
    g = dedup(g.reset_index(drop=True))
    stats["toza"] = len(g)
    stats["dublikat"] = stats["qamrov_ichida_xom"] - stats["toza"]
    shahar = int((g["soato"] // 1000 == 1726).sum())
    stats["toshkent_shahri_osm"] = shahar
    stats["toshkent_shahri_rasmiy"] = RASMIY_BOGCHA_TOSHKENT
    stats["osm_toliqlik_foiz"] = round(100 * shahar / RASMIY_BOGCHA_TOSHKENT, 1)

    # --- Turar-joy (ixtiyoriy) ---
    tj_path = RAW / "turarjoy.geojson"
    if tj_path.exists():
        tj = gpd.read_file(tj_path)
        tj = tj[tj.geom_type.isin(["Polygon", "MultiPolygon"])].to_crs(METRIC_CRS)
        tj["geometry"] = tj.geometry.make_valid()  # OSM'da 2 ta noto'g'ri chizilgan relation bor
        tj_union = tj.union_all()
        stats["turarjoy_filtri"] = True
    else:
        tj_union = None
        stats["turarjoy_filtri"] = False

    # --- To'r: har bir nuqtadan eng yaqin bog'chagacha masofa ---
    xmin, ymin, xmax, ymax = t.total_bounds
    xs = np.arange(xmin, xmax, GRID_M) + GRID_M / 2
    ys = np.arange(ymin, ymax, GRID_M) + GRID_M / 2
    xx, yy = np.meshgrid(xs, ys)
    pts = gpd.GeoDataFrame(geometry=[Point(x, y) for x, y in zip(xx.ravel(), yy.ravel())], crs=METRIC_CRS)
    pts = gpd.sjoin(pts, t, predicate="within").drop(columns="index_right").reset_index(drop=True)
    if tj_union is not None:
        pts = pts[pts.within(tj_union)].reset_index(drop=True)
    kxy = np.c_[g.geometry.x, g.geometry.y]
    pxy = np.c_[pts.geometry.x, pts.geometry.y]
    dmin = np.full(len(pts), np.inf)
    for s in range(0, len(pts), 2000):  # xotira tejash uchun bo'laklab
        d = np.sqrt(((pxy[s:s + 2000, None, :] - kxy[None, :, :]) ** 2).sum(-1))
        dmin[s:s + 2000] = d.min(1)
    pts["eng_yaqin_m"] = dmin.round()
    pts["oq_dog"] = pts["eng_yaqin_m"] > RADIUS_M

    # --- Tuman ko'rsatkichlari (faqat rasmiy + o'lchangan) ---
    agg = pts.groupby("soato").agg(oq_dog_ulush=("oq_dog", "mean"), eng_uzoq_m=("eng_yaqin_m", "max"))
    agg["oq_dog_ulush"] = (agg["oq_dog_ulush"] * 100).round(1)
    cnt = g.groupby("soato").size().rename("bogcha_osm")
    df = t.merge(hud, on="soato", how="left").merge(agg, on="soato", how="left").merge(cnt, on="soato", how="left")
    df["bogcha_osm"] = df["bogcha_osm"].fillna(0).astype(int)
    df["osish_signali"] = (df["yosh_0_2"] / df["yosh_3_5"]).round(2)  # rasmiy / rasmiy
    df["bola_3_5_per_bogcha_osm"] = (df["yosh_3_5"] / df["bogcha_osm"].replace(0, np.nan)).round()

    # Ranglar (chegaralarimiz ochiq yoziladi)
    df["holat"] = pd.cut(df["oq_dog_ulush"], [-1, 10, 30, 101], labels=["yashil", "sariq", "qizil"]).astype(str)
    df["holat_kelajak"] = pd.cut(df["osish_signali"], [0, 0.9, 1.1, 99], labels=["yashil", "sariq", "qizil"]).astype(str)

    # --- Nomzodlar: har tumanda bog'chadan eng uzoq nuqta ---
    idx = pts.groupby("soato")["eng_yaqin_m"].idxmax()
    cand = pts.loc[idx, ["soato", "eng_yaqin_m", "geometry"]].merge(
        df[["soato", "nomi", "osish_signali", "yosh_0_2", "yosh_3_5"]], on="soato")
    cand = cand.sort_values("osish_signali", ascending=False)

    df.to_crs("EPSG:4326").to_file(OUT / "tumanlar_metrika.geojson", driver="GeoJSON")
    g.to_crs("EPSG:4326")[["nom", "raqam", "soato", "geometry"]].to_file(OUT / "bogchalar_toza.geojson", driver="GeoJSON")
    gpd.GeoDataFrame(cand, crs=METRIC_CRS).to_crs("EPSG:4326").to_file(OUT / "nomzodlar.geojson", driver="GeoJSON")
    (OUT / "hisobot.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps(stats, ensure_ascii=False))
    print(df[["nomi", "yosh_0_2", "yosh_3_5", "osish_signali", "bogcha_osm", "oq_dog_ulush",
              "holat", "holat_kelajak"]].sort_values("osish_signali", ascending=False).to_string(index=False))


if __name__ == "__main__":
    main()
