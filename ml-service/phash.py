"""
Perceptual hash фото для /ml/hash.
- Если рядом лежит бинарник ./phash (C++ утилита Влада) — вызываем его.
- Иначе фолбэк: imagehash.phash на Python (тот же формат: 16 hex = 64 бита).
ВАЖНО: хэши C++ и imagehash НЕ совместимы между собой (разный порядок бит и медиана).
База хэшей у Эльдара должна быть построена тем же способом, что и проверка (смотри поле "engine").
"""
import os
import re
import subprocess
import tempfile
from io import BytesIO
from pathlib import Path

HERE = Path(__file__).parent
BINARY = HERE / "phash"
HEX16 = re.compile(r"^[0-9a-f]{16}$")


def engine():
    return "cpp" if BINARY.exists() and os.access(BINARY, os.X_OK) else "imagehash"


def _cpp(data):
    # временный файл: утилита читает путь; удаляем сразу после вызова
    fd, path = tempfile.mkstemp(suffix=".img")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        # список аргументов, без shell и без пользовательских строк в команде
        r = subprocess.run([str(BINARY), path], capture_output=True, text=True, timeout=5)
    finally:
        os.remove(path)
    h = r.stdout.strip().lower()
    if r.returncode != 0 or not HEX16.match(h):
        return None
    return h


def _python(data):
    import imagehash
    from PIL import Image
    try:
        img = Image.open(BytesIO(data))
        img.load()
    except Exception:
        return None
    return str(imagehash.phash(img))  # 8x8 -> 16 hex


def phash(data: bytes):
    """Байты фото -> 16 hex или None, если это не изображение."""
    return _cpp(data) if engine() == "cpp" else _python(data)
