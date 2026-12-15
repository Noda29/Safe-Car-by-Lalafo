"""
Детекция госномеров для ML-сервиса.
Модель грузится один раз (load_model), потом detect() вызывается на каждое фото.
Рамки возвращаются в долях кадра [x, y, w, h] — этот формат ждёт фронт.
"""
import os
import time
import zipfile
from pathlib import Path

os.environ["HF_HUB_DISABLE_XET"] = "1"  # обычная загрузка (xet однажды оборвала файл)

import cv2
import numpy as np

HERE = Path(__file__).parent
CANDIDATES = [
    ("Murd0ck/LicensePlateDetector_YOLOv8n", "best.pt"),
    ("Koushim/yolov8-license-plate-detection", "best.pt"),
]
CONF = 0.25  # низкий порог: лучше лишний раз размыть, чем пропустить номер

_model = None
_model_name = None


def load_model():
    """Скачивает (если надо) и загружает первую рабочую модель из CANDIDATES."""
    global _model, _model_name
    if _model is not None:
        return _model
    from huggingface_hub import hf_hub_download
    from ultralytics import YOLO

    for repo, fname in CANDIDATES:
        try:
            folder = HERE / "weights" / repo.replace("/", "__")
            path = hf_hub_download(repo_id=repo, filename=fname, local_dir=folder)
            if not zipfile.is_zipfile(path):
                continue
            _model, _model_name = YOLO(path), repo
            return _model
        except Exception as e:
            print(f"{repo}: не загрузилась ({e})")
    raise RuntimeError("Ни одна модель номеров не загрузилась")


def model_name():
    return _model_name


def decode_image(data: bytes):
    """Байты файла -> картинка OpenCV. None, если это не изображение."""
    arr = np.frombuffer(data, dtype=np.uint8)
    return cv2.imdecode(arr, cv2.IMREAD_COLOR)


def detect(img, conf=CONF):
    """Возвращает словарь в формате контракта /ml/detect."""
    model = load_model()
    h, w = img.shape[:2]
    t0 = time.perf_counter()
    res = model.predict(img, conf=conf, verbose=False)[0]
    ms = (time.perf_counter() - t0) * 1000

    boxes, confs = [], []
    for xyxy, c in zip(res.boxes.xyxy.cpu().numpy(), res.boxes.conf.cpu().numpy()):
        x1, y1, x2, y2 = [float(v) for v in xyxy]
        # пиксели -> доли кадра, округляем до 4 знаков
        boxes.append([round(x1 / w, 4), round(y1 / h, 4), round((x2 - x1) / w, 4), round((y2 - y1) / h, 4)])
        confs.append(round(float(c), 3))
    return {"width": w, "height": h, "boxes": boxes, "conf": confs, "ms": round(ms)}
