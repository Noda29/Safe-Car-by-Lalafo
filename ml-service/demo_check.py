"""
Прогон демо-потока Safe Car (раздел 6 ТЗ) одной командой.

  python demo_check.py                         # напрямую в ML-сервис (:8000, /ml/*)
  python demo_check.py http://localhost:8080   # через Java-бэкенд (/api/*) — полный поток
  python demo_check.py https://<адрес>         # задеплоенный сервис: ML или Java определяется сам

Шаг 5 (скачанное фото без GPS) проверяется руками во фронте: exiftool photo.jpg | grep GPS
"""
import io
import sys
from pathlib import Path

import requests
from PIL import Image

HERE = Path(__file__).parent
BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000").rstrip("/")


def is_java(base):
    """Java отвечает на /api/health, ML — на /ml/health."""
    try:
        return requests.get(base + "/api/health", timeout=30).status_code == 200
    except requests.RequestException:
        return False


API = is_java(BASE)
P = "/api" if API else "/ml"

def demo_images():
    """Без своих тестовых фото берём картинки из примеров фронта (frontend/demo.js).
    CAR — белая Camry с рамками (на живом сервисе уже в базе как demo-uluk-repeat),
    OTHER — красная Camry (с ней не совпадает), так что база не засоряется."""
    import base64, re
    js = (HERE.parent / "frontend" / "demo.js").read_text()
    img = lambda name: base64.b64decode(re.search(name + r' = "data:image/jpeg;base64,([A-Za-z0-9+/=]+)', js).group(1))
    return img("REPEAT_IMAGE"), img("DEMO_IMAGE")


photos = sorted((HERE / "test_kg").glob("*.jpg"))
if len(photos) > 10:
    CAR, OTHER = photos[0], photos[10]
else:
    CAR, OTHER = demo_images()

FRAUD = {"description": "Toyota Camry 70 2019. Срочно! Я сейчас в Москве, машина в Бишкеке у брата. "
                        "Бронь после предоплаты $500 на карту. Пишите только в WhatsApp.",
         "price": 11800, "currency": "USD", "photoDuplicate": False}
NORMAL = {"description": "Toyota Camry 70 2019. Один хозяин, не бит, не крашен. Учёт КР. "
                         "Осмотр в любое время, можно на СТО. Небольшой торг.",
          "price": 17000, "currency": "USD", "photoDuplicate": False}

ok_all = True


def check(name, cond, info):
    global ok_all
    ok_all &= bool(cond)
    print(f"{'✅' if cond else '❌'} {name}: {info}")


def post_file(path_or_bytes, endpoint, **data):
    content = path_or_bytes if isinstance(path_or_bytes, bytes) else Path(path_or_bytes).read_bytes()
    r = requests.post(BASE + endpoint, files={"file": ("photo.jpg", content, "image/jpeg")}, data=data, timeout=30)
    return r.status_code, (r.json() if r.headers.get("content-type", "").startswith("application/json") else r.text)


def resized_copy(path):
    """Тот же кадр, уменьшенный в 2 раза и пережатый — как «украденное» фото."""
    im = Image.open(io.BytesIO(path) if isinstance(path, bytes) else path).convert("RGB")
    buf = io.BytesIO()
    im.resize((im.width // 2, im.height // 2)).save(buf, "JPEG", quality=60)
    return buf.getvalue()


print(f"Демо-поток через {BASE}{P}\n")
try:
    h = requests.get(BASE + P + "/health", timeout=5).json()
    print("health:", h, "\n")
except Exception as e:
    print("❌ сервис не отвечает:", e)
    sys.exit(1)

# 1. Фото с номером -> рамки
code, d = post_file(CAR, P + "/detect")
check("1. Номер найден на фото", code == 200 and d.get("boxes"), f"{getattr(CAR, 'name', 'демо-фото')}: {d.get('boxes') if code == 200 else d}")

# 2. Мошенническое объявление -> high
r = requests.post(BASE + P + "/assess", json=FRAUD, timeout=10).json()
check("2. Предоплата + цена ниже рынка -> высокий риск", r.get("level") == "high", f"{r.get('score')} {r.get('level')} | {r.get('reasons')}")

# 3. Фото уже было в другом объявлении
dup = resized_copy(CAR)
if API:
    if not post_file(CAR, "/api/photo-check")[1].get("duplicate"):  # уже в базе (seed_demo_photos.py) — не дублируем
        post_file(CAR, "/api/photo-register", listingId="demo-check-1")
    c1, d1 = post_file(dup, "/api/photo-check")
    c2, d2 = post_file(OTHER, "/api/photo-check")
    check("3. Дубль фото найден", c1 == 200 and d1.get("duplicate"), str(d1))
    check("3. Другое фото — не дубль", c2 == 200 and not d2.get("duplicate"), str(d2))
else:
    a = post_file(CAR, "/ml/hash")[1]["phash"]
    b = post_file(dup, "/ml/hash")[1]["phash"]
    c = post_file(OTHER, "/ml/hash")[1]["phash"]
    dist = lambda x, y: bin(int(x, 16) ^ int(y, 16)).count("1")
    check("3. Копия фото близка по pHash (порог 16)", dist(a, b) <= 16, f"расстояние {dist(a, b)}")
    check("3. Другое фото далеко", dist(a, c) > 16, f"расстояние {dist(a, c)}")

# 4. Нормальное объявление -> low
r = requests.post(BASE + P + "/assess", json=NORMAL, timeout=10).json()
check("4. Нормальное объявление -> низкий риск", r.get("level") == "low", f"{r.get('score')} {r.get('level')} | {r.get('reasons')}")

# Ошибки: не картинка
code, d = post_file(b"not an image", P + "/detect")
check("Ошибка: не картинка -> 400", code == 400, f"{code} {d}")

print("\n5. Скачать фото во фронте и проверить: exiftool photo.jpg | grep GPS  (должно быть пусто)")
print("\nИТОГ:", "всё ок ✅" if ok_all else "есть проблемы ❌")
