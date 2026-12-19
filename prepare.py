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
import hashlib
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
            if pd.isna(a) or pd.isna(b) or a == b:  # nomsiz/raqamsiz obyekt NaN bo'lib keladi
                removed.add(j)
    return g.loc[keep].copy()


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def check_inputs(stats):
    """Kirish fayllarining sha256 xeshini hisoblaydi va data/raw/checksums.json bilan solishtiradi.
    Birinchi ishga tushganda fayl yaratiladi; keyin fayl o'zgarsa — ogohlantiradi."""
    files = ["hududlar.csv", "bogchalar_rasmiy.csv", "bogchalar.csv", "bogchalar.geojson", "bogchalar_qoshimcha.geojson", "tekshiruv.csv", "tumanlar.geojson", "turarjoy.geojson"]
    now = {f: sha256(RAW / f) for f in files if (RAW / f).exists()}
    ref_path = RAW / "checksums.json"
    changed = []
    if ref_path.exists():
        ref = json.loads(ref_path.read_text(encoding="utf-8"))
        changed = [f for f, h in now.items() if f in ref and ref[f] != h]
        if changed:
            print("⚠️ Kirish fayllari o'zgargan:", changed,
                  "— agar bu ataylab yangilanish bo'lsa, data/raw/checksums.json ni o'chirib, qayta ishga tushiring.")
    else:
        ref_path.write_text(json.dumps(now, indent=2), encoding="utf-8")
    stats["kirish_sha256"] = now
    stats["ozgargan_fayllar"] = changed


def load_official():
    """data.egov.uz: Maktabgacha ta'lim agentligining rasmiy bog'chalar ro'yxati (1-017-0006 davlat, 1-017-0007 nodavlat).
    Kutilgan ustunlar: lat, lon (majburiy); nomi, turi, orinlar (ixtiyoriy).
    Kenglik/uzunlik almashib qolgan qatorlar avtomatik tuzatiladi (O'zbekistonda lat ~37–46, lon ~55–74)."""
    path = RAW / "bogchalar_rasmiy.csv"
    if not path.exists():
        path = RAW / "bogchalar.csv"  # Diyorbekning birlashgan fayli: manba = osm / egov_0006 / egov_0007
    if not path.exists():
        return None, {}
    df = pd.read_csv(path)
    df.columns = [c.strip().lower() for c in df.columns]
    if "manba" in df:
        df = df[df["manba"].astype(str).str.startswith("egov")].copy()  # OSM qismi bogchalar.geojson'dan olinadi
    raw_n = len(df)
    oldin_tuzatilgan = int(df["koordinata_almashtirildi"].astype(str).str.strip().str.lower().isin(["ha", "true", "1", "yes"]).sum()) if "koordinata_almashtirildi" in df else 0
    df["lat"] = pd.to_numeric(df["lat"], errors="coerce")
    df["lon"] = pd.to_numeric(df["lon"], errors="coerce")
    swap = df["lat"] > df["lon"]
    df.loc[swap, ["lat", "lon"]] = df.loc[swap, ["lon", "lat"]].values
    ok = df["lat"].between(37, 46) & df["lon"].between(55, 74)
    df = df[ok].copy()
    g = gpd.GeoDataFrame(df, geometry=gpd.points_from_xy(df["lon"], df["lat"]), crs="EPSG:4326").to_crs(METRIC_CRS)
    g["nom"] = g["nomi"] if "nomi" in g else None
    if "orinlar" in g and g["orinlar"].notna().sum() == 0:
        g = g.drop(columns="orinlar")
    g["manba"] = "rasmiy"
    tur = g["turi"].astype(str).str.strip().str.lower() if "turi" in g else pd.Series("", index=g.index)
    g["turi"] = np.where(tur.str.startswith("nodavlat"), "nodavlat", np.where(tur.str.startswith("davlat"), "davlat", "noma'lum"))
    info = {"rasmiy_xom": raw_n, "rasmiy_koordinata_almashgan": int(swap.sum()) + oldin_tuzatilgan,
            "rasmiy_koordinatasi_yaroqsiz": int((~ok).sum())}
    return g, info


def main():
    hud = pd.read_csv(RAW / "hududlar.csv")
    stats = {}
    check_inputs(stats)

    # --- Tumanlar ---
    t = gpd.read_file(RAW / "tumanlar.geojson")
    t = t[t.geom_type.isin(["Polygon", "MultiPolygon"])].copy()
    t["geometry"] = t.geometry.make_valid()  # OSM'dagi noto'g'ri poligonlar union/dissolve'ni buzmasin
    t["soato"] = t.apply(match_soato, axis=1)
    t = t[t["soato"].notna()].copy()
    t["soato"] = t["soato"].astype(int)
    t = t.dissolve(by="soato", as_index=False)[["soato", "geometry"]].to_crs(METRIC_CRS)
    stats["chegarasi_topilmagan_soato"] = sorted(set(SOATO_KEYS) - set(t["soato"]))

    # --- Bog'chalar ---
    g = gpd.read_file(RAW / "bogchalar.geojson")
    # Qo'shimcha OSM obyektlari: amenity=kindergarten tegi yo'q, lekin building=kindergarten
    # yoki nomida bog'cha/DMTT/детский сад bor (qo'lda ko'rib chiqilgan ro'yxat)
    extra = RAW / "bogchalar_qoshimcha.geojson"
    if extra.exists():
        q = gpd.read_file(extra).to_crs(g.crs)
        stats["osm_qoshimcha_teg"] = len(q)
        g = pd.concat([g, q], ignore_index=True)
        g = gpd.GeoDataFrame(g, geometry="geometry", crs=q.crs)
    stats["osm_xom"] = len(g)
    g = g[g.geometry.notna()].to_crs(METRIC_CRS)
    g["geometry"] = g.geometry.centroid
    g["nom"] = None
    for col in ["name:ru", "name:uz", "name"]:  # oxirgisi ustun
        if col in g:
            g["nom"] = g[col].where(g[col].notna(), g["nom"])
    g["raqam"] = g["nom"].apply(extract_number)
    g = gpd.sjoin(g, t, how="inner", predicate="within").drop(columns="index_right")
    stats["qamrov_ichida_xom"] = len(g)
    g = dedup(g.reset_index(drop=True))
    stats["toza"] = len(g)
    stats["dublikat"] = stats["qamrov_ichida_xom"] - stats["toza"]
    g["manba"] = "osm"
    g["turi"] = "noma'lum"  # OSM'da bog'cha turi ishonchli belgilanmagan

    # Rasmiy ro'yxat bo'lsa — asosiy manba; OSM'dan faqat rasmiy nuqtadan 100 m dan uzoqdagilari qo'shiladi
    off, info = load_official()
    stats.update(info)
    if off is not None:
        off = gpd.sjoin(off, t, how="inner", predicate="within").drop(columns="index_right")
        stats["rasmiy_qamrovda"] = len(off)
        near = off.buffer(100).union_all() if len(off) else None
        osm_extra = g[~g.within(near)] if near is not None else g
        stats["osm_qoshimcha"] = len(osm_extra)
        keep = ["nom", "raqam", "soato", "manba", "turi", "geometry"] + (["orinlar"] if "orinlar" in off else [])
        off["raqam"] = off["nom"].apply(extract_number)
        g = pd.concat([off[[c for c in keep if c in off]], osm_extra], ignore_index=True)
        g = gpd.GeoDataFrame(g, geometry="geometry", crs=METRIC_CRS)
    stats["jami_bogcha"] = len(g)
    shahar = int((g["soato"].astype(int) // 1000 == 1726).sum())
    stats["toshkent_shahri_osm"] = shahar
    stats["toshkent_shahri_rasmiy"] = RASMIY_BOGCHA_TOSHKENT
    stats["osm_toliqlik_foiz"] = round(100 * shahar / RASMIY_BOGCHA_TOSHKENT, 1)

    # --- Turar-joy (ixtiyoriy) ---
    tj_path = RAW / "turarjoy.geojson"
    if tj_path.exists():
        tj = gpd.read_file(tj_path)
        tj = tj[tj.geom_type.isin(["Polygon", "MultiPolygon"])].to_crs(METRIC_CRS)
        tj["geometry"] = tj.geometry.make_valid()  # OSM'da noto'g'ri poligonlar bor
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
    cnt = g.groupby("soato").size().rename("bogcha_osm")  # nomi tarixiy: endi rasmiy + OSM
    df = t.merge(hud, on="soato", how="left").merge(agg, on="soato", how="left").merge(cnt, on="soato", how="left")
    df["bogcha_osm"] = df["bogcha_osm"].fillna(0).astype(int)
    rasmiy_cnt = g[g["manba"] == "rasmiy"].groupby("soato").size().rename("bogcha_rasmiy")
    df = df.merge(rasmiy_cnt, on="soato", how="left")
    df["bogcha_rasmiy"] = df["bogcha_rasmiy"].fillna(0).astype(int)
    for tur in ["davlat", "nodavlat"]:  # faqat rasmiy ro'yxat bo'yicha (OSM'da tur yo'q)
        c = g[g["turi"] == tur].groupby("soato").size().rename(f"bogcha_{tur}")
        df = df.merge(c, on="soato", how="left")
        df[f"bogcha_{tur}"] = df[f"bogcha_{tur}"].fillna(0).astype(int)
    df["davlat_ulush_foiz"] = (100 * df["bogcha_davlat"] / (df["bogcha_davlat"] + df["bogcha_nodavlat"]).replace(0, np.nan)).round(1)
    df["bola_3_5_per_davlat"] = (df["yosh_3_5"] / df["bogcha_davlat"].replace(0, np.nan)).round()
    if "orinlar" in g:  # rasmiy ro'yxatdagi sig'im — faqat ro'yxatdagi bog'chalar yig'indisi
        orin = pd.to_numeric(g["orinlar"], errors="coerce").groupby(g["soato"]).sum(min_count=1).rename("orinlar_royxat")
        df = df.merge(orin, on="soato", how="left")
    df["osish_signali"] = (df["yosh_0_2"] / df["yosh_3_5"]).round(3)  # rasmiy / rasmiy; 3 xona — chegaradagi qiymatlar ko'rinsin
    df["bola_3_5_per_bogcha_osm"] = (df["yosh_3_5"] / df["bogcha_osm"].replace(0, np.nan)).round()

    # OSM ishonchliligi: tumanda OSM'dagi bitta bog'chaga to'g'ri keladigan 3–5 yoshli bolalar soni
    # Toshkent shahri tumanlari medianasidan 3 barobar ko'p bo'lsa (yoki bog'cha 0 ta) — OSM bu tumanni
    # yetarli qamramagan deb belgilaymiz: oq dog' va joy tavsiyasi bu tuman uchun ko'rsatilmaydi.
    city = df["soato"] // 1000 == 1726
    med = df.loc[city, "bola_3_5_per_bogcha_osm"].median()
    df["osm_ishonchli"] = (df["bogcha_osm"] > 0) & (df["bola_3_5_per_bogcha_osm"] <= 3 * med)
    stats["osm_mezon"] = f"3–5 yoshli bola / OSM bog'cha <= 3 x shahar medianasi ({med:.0f}) = {3 * med:.0f}"
    stats["osm_ishonchsiz_tumanlar"] = df.loc[~df["osm_ishonchli"], "nomi"].tolist()

    # Ranglar (chegaralarimiz ochiq yoziladi)
    df["holat"] = pd.cut(df["oq_dog_ulush"], [-1, 10, 30, 101], labels=["yashil", "sariq", "qizil"]).astype(str)
    df.loc[~df["osm_ishonchli"], "holat"] = "kulrang"  # ma'lumot yetarli emas
    df["holat_kelajak"] = pd.cut(df["osish_signali"], [0, 0.9, 1.1, 99], labels=["yashil", "sariq", "qizil"], right=False).astype(str)

    # --- Joyida tekshiruv natijalari (sun'iy yo'ldosh rasmi bo'yicha qo'lda): data/raw/tekshiruv.csv ---
    # ustunlar: lat, lon, holat (tasdiqlandi / rad), izoh. "rad" nuqtaning 300 m atrofi nomzod bo'lmaydi.
    tek = None
    if (RAW / "tekshiruv.csv").exists():
        tdf = pd.read_csv(RAW / "tekshiruv.csv")
        tek = gpd.GeoDataFrame(tdf, geometry=gpd.points_from_xy(tdf["lon"], tdf["lat"]), crs="EPSG:4326").to_crs(METRIC_CRS)
        rad = tek[tek["holat"].str.strip() == "rad"]
        if len(rad):
            pts = pts[~pts.within(rad.buffer(300).union_all())]
        stats["tekshiruv_rad_etilgan"] = rad["izoh"].fillna("").tolist()

    # --- Nomzodlar: har tumanda bog'chadan eng uzoq nuqta ---
    idx = pts.groupby("soato")["eng_yaqin_m"].idxmax()
    cand = pts.loc[idx, ["soato", "eng_yaqin_m", "geometry"]].merge(
        df[["soato", "nomi", "osish_signali", "yosh_0_2", "yosh_3_5"]], on="soato")
    cand = cand[cand["soato"].isin(df.loc[df["osm_ishonchli"], "soato"])]  # OSM ishonchsiz tumanlarga tavsiya yo'q
    cand = cand.sort_values("osish_signali", ascending=False)
    # Filtr: eng uzoq nuqta ham 1 km ichida bo'lsa, tumanda oq dog' yo'q — tavsiya berilmaydi
    stats["oq_dogsiz_tumanlar"] = cand.loc[cand["eng_yaqin_m"] <= RADIUS_M, "nomi"].tolist()
    cand = cand[cand["eng_yaqin_m"] > RADIUS_M]
    # Bir-biridan 1 km ichidagi nomzodlar — bitta joy: signali yuqori tumandagisi qoladi
    keep, birlash = [], []
    for i, r in cand.iterrows():
        yaqin = [k for k in keep if cand.at[k, "geometry"].distance(r.geometry) <= RADIUS_M]
        if yaqin:
            birlash.append(f"{r['nomi']} → {cand.at[yaqin[0], 'nomi']}")
        else:
            keep.append(i)
    cand = cand.loc[keep]
    stats["birlashtirilgan_nomzodlar"] = birlash
    cand["tekshiruv"] = "tekshirilmagan"
    if tek is not None:
        ok = tek[tek["holat"].str.strip() == "tasdiqlandi"]
        if len(ok):
            cand.loc[cand.within(ok.buffer(300).union_all()), "tekshiruv"] = "tasdiqlandi (sun'iy yo'ldosh)"

    df.to_crs("EPSG:4326").to_file(OUT / "tumanlar_metrika.geojson", driver="GeoJSON")
    g.to_crs("EPSG:4326")[["nom", "raqam", "soato", "manba", "turi", "geometry"]].to_file(OUT / "bogchalar_toza.geojson", driver="GeoJSON")
    # Ochiq ma'lumotni qaytarish: tozalangan, birlashtirilgan ro'yxat (ODbL — OSM qismi tufayli)
    w = g.to_crs("EPSG:4326")
    ochiq = pd.DataFrame({
        "nomi": w["nom"], "turi": w["turi"],
        "manba": w["manba"].map({"rasmiy": "data.egov.uz (Maktabgacha ta'lim agentligi)", "osm": "OpenStreetMap"}),
        "lat": w.geometry.y.round(6), "lon": w.geometry.x.round(6), "tuman_soato": w["soato"].astype(int),
    }).merge(df[["soato", "nomi"]].rename(columns={"soato": "tuman_soato", "nomi": "tuman"}), on="tuman_soato", how="left")
    ochiq.to_csv(OUT / "bogchalar_ochiq.csv", index=False, encoding="utf-8")
    stats["ochiq_fayl_qatorlar"] = len(ochiq)
    gpd.GeoDataFrame(cand, crs=METRIC_CRS).to_crs("EPSG:4326").to_file(OUT / "nomzodlar.geojson", driver="GeoJSON")
    (OUT / "hisobot.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps(stats, ensure_ascii=False))
    print(df[["nomi", "yosh_0_2", "yosh_3_5", "osish_signali", "bogcha_osm", "oq_dog_ulush",
              "holat", "holat_kelajak"]].sort_values("osish_signali", ascending=False).to_string(index=False))


if __name__ == "__main__":
    main()
