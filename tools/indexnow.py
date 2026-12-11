#!/usr/bin/env python3
"""Új vagy módosult oldalak bejelentése az IndexNow-nak (Bing, Seznam, Yandex, Naver).

A tools/publish.py által írt tools/.valtozott-urlek.txt listát küldi el.
A Google nem használja az IndexNow-t: ott a sitemap.xml pontos <lastmod>
értéke a jelzés, amelyet a publish.py tart karban.
"""
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOST = "tothtamasepitesz.hu"

urls = [u for u in (ROOT / "tools" / ".valtozott-urlek.txt").read_text().split() if u]
if not urls:
    print("Nincs bejelentendő oldal.")
    sys.exit(0)

# a kulcsfájl a gyökérben: <kulcs>.txt, tartalma maga a kulcs
keys = [p for p in ROOT.glob("*.txt")
        if len(p.stem) == 32 and p.read_text().strip() == p.stem]
if not keys:
    print("Nem található IndexNow kulcsfájl a gyökérben — kihagyva.")
    sys.exit(0)
key = keys[0].stem

req = urllib.request.Request(
    "https://api.indexnow.org/indexnow",
    data=json.dumps({"host": HOST, "key": key,
                     "keyLocation": f"https://{HOST}/{key}.txt",
                     "urlList": urls}).encode(),
    headers={"Content-Type": "application/json; charset=utf-8"})
try:
    with urllib.request.urlopen(req, timeout=30) as r:
        print(f"IndexNow: {r.status} — {len(urls)} oldal bejelentve")
except Exception as ex:  # a bejelentés hibája ne buktassa el a telepítést
    print(f"IndexNow hiba (a telepítés ettől még sikeres): {ex}")
for u in urls:
    print("  ", u)
