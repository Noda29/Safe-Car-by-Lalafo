"""
Заливает демо-базу фото в Java-бэкенд (/api/photo-register), чтобы на демо сработал шаг
«это фото уже встречалось в другом объявлении».

  python seed_demo_photos.py https://safe-car-backend-production.up.railway.app

Можно запускать повторно (после каждого передеплоя бэкенда база в контейнере может обнулиться):
фото, которое уже есть в базе с тем же listingId, второй раз не добавляется.

Какие фото в базе — печатается в конце и пишется в demo_photos_in_base.txt.
test_kg[10] специально НЕ заливаем: demo_check.py использует его как «другое фото, не дубль».
"""
import sys
from pathlib import Path

import requests

HERE = Path(__file__).parent
BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8080").rstrip("/")

kg = sorted((HERE / "test_kg").glob("*.jpg"))
web = sorted(p for p in (HERE / "test_images").iterdir() if p.suffix.lower() in (".jpg", ".jpeg", ".png"))
PHOTOS = [(f"demo-{i + 1:02d}", p) for i, p in enumerate([*kg[:10], *kg[11:16], *web[:10]])]


def post(path, photo, **data):
    with open(photo, "rb") as f:
        r = requests.post(BASE + path, files={"file": (photo.name, f)}, data=data, timeout=60)
    r.raise_for_status()
    return r.json()


added = skipped = 0
for listing_id, photo in PHOTOS:
    check = post("/api/photo-check", photo)
    if any(m["listingId"] == listing_id and m["distance"] == 0 for m in check["matches"]):
        skipped += 1
        continue
    post("/api/photo-register", photo, listingId=listing_id)
    added += 1

lines = [f"{lid}\t{p.parent.name}/{p.name}" for lid, p in PHOTOS]
(HERE / "demo_photos_in_base.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
print(f"{BASE}: добавлено {added}, уже было {skipped}, всего в демо-базе {len(PHOTOS)} фото")
print("\n".join(lines))
