"""
Детекция госномеров для ML-сервиса.
Модель — YOLOv8n (Murd0ck/LicensePlateDetector_YOLOv8n), экспортирована в ONNX:
так сервису не нужен torch (~600 МБ), хватает onnxruntime (~15 МБ) и ~300 МБ RAM.
Модель грузится один раз (load_model), потом detect() вызывается на каждое фото.
Рамки возвращаются в долях кадра [x, y, w, h] — этот формат ждёт фронт.
"""
import time
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).parent
MODEL_PATH = HERE / "models" / "plates.onnx"
MODEL_NAME = "Murd0ck/LicensePlateDetector_YOLOv8n (onnx)"
SIZE = 640   # размер входа сети
CONF = 0.25  # низкий порог: лучше лишний раз размыть, чем пропустить номер
IOU = 0.7    # порог NMS, как в ultralytics по умолчанию

_session = None


def load_model():
    global _session
    if _session is None:
        import onnxruntime as ort
        _session = ort.InferenceSession(str(MODEL_PATH), providers=["CPUExecutionProvider"])
    return _session


def model_name():
    return MODEL_NAME if _session is not None else None


def decode_image(data: bytes):
    """Байты файла -> картинка OpenCV. None, если это не изображение."""
    arr = np.frombuffer(data, dtype=np.uint8)
    return cv2.imdecode(arr, cv2.IMREAD_COLOR)


def letterbox(img):
    """Уменьшаем с сохранением пропорций (длинная сторона 640) и добиваем серым
    до кратного 32 — так же, как ultralytics. Фото 3:4 -> вход 480x640."""
    h, w = img.shape[:2]
    r = min(SIZE / h, SIZE / w)
    nw, nh = round(w * r), round(h * r)
    pw, ph = (SIZE - nw) % 32, (SIZE - nh) % 32  # поля только до кратного 32
    resized = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_LINEAR)
    left, top = round(pw / 2 - 0.1), round(ph / 2 - 0.1)
    canvas = np.full((nh + ph, nw + pw, 3), 114, dtype=np.uint8)
    canvas[top:top + nh, left:left + nw] = resized
    return canvas, r, left, top


def detect(img, conf=CONF):
    """Возвращает словарь в формате контракта /ml/detect."""
    sess = load_model()
    h, w = img.shape[:2]
    t0 = time.perf_counter()

    canvas, r, left, top = letterbox(img)
    blob = cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB).transpose(2, 0, 1)[None].astype(np.float32) / 255
    out = sess.run(None, {sess.get_inputs()[0].name: blob})[0][0].T  # (N, 5): cx, cy, w, h, score

    out = out[out[:, 4] >= conf]
    # центр/размер на холсте 640 -> левый верхний угол и размер в пикселях исходного фото
    x1 = np.clip((out[:, 0] - out[:, 2] / 2 - left) / r, 0, w)
    y1 = np.clip((out[:, 1] - out[:, 3] / 2 - top) / r, 0, h)
    x2 = np.clip((out[:, 0] + out[:, 2] / 2 - left) / r, 0, w)
    y2 = np.clip((out[:, 1] + out[:, 3] / 2 - top) / r, 0, h)
    rects = np.stack([x1, y1, x2 - x1, y2 - y1], axis=1)
    keep = cv2.dnn.NMSBoxes(rects.tolist(), out[:, 4].tolist(), conf, IOU)
    keep = sorted(np.array(keep).flatten(), key=lambda i: -out[i, 4])  # сначала уверенные
    ms = (time.perf_counter() - t0) * 1000

    boxes = [[round(float(rects[i, 0]) / w, 4), round(float(rects[i, 1]) / h, 4),
              round(float(rects[i, 2]) / w, 4), round(float(rects[i, 3]) / h, 4)] for i in keep]
    confs = [round(float(out[i, 4]), 3) for i in keep]
    return {"width": w, "height": h, "boxes": boxes, "conf": confs, "ms": round(ms)}
