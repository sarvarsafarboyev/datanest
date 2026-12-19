"""
Manbalarni tekshirish: data/raw/manbalar.csv dagi har bir rasmiy faylni
manbasidan qayta yuklab, sha256 xeshini yozilgan qiymat bilan solishtiradi.

Ishga tushirish (internet kerak):  python scripts/verify_sources.py
Natija: har bir manba uchun MOS / O'ZGARGAN / YUKLANMADI.
"""
import csv
import hashlib
import sys
import urllib.request
from pathlib import Path

MANBALAR = Path(__file__).resolve().parent.parent / "data" / "raw" / "manbalar.csv"


def main():
    rows = list(csv.DictReader(open(MANBALAR, encoding="utf-8")))
    seen, bad = set(), 0
    for r in rows:
        url, want = r["havola"], r["sha256"].strip().lower()
        if url in seen:
            continue
        seen.add(url)
        try:
            with urllib.request.urlopen(url, timeout=60) as resp:
                got = hashlib.sha256(resp.read()).hexdigest()
        except Exception as e:  # tarmoq xatosi
            print(f"YUKLANMADI  {r['kod']}  {url}  ({e})")
            bad += 1
            continue
        status = "MOS" if got == want else "O'ZGARGAN"
        bad += status != "MOS"
        print(f"{status:10}  {r['kod']}  {r['manba_nomi'][:60]}")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
