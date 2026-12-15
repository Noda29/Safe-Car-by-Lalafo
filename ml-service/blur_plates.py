"""
Шаг 1: найти и размыть номера на фото машин.

Как запускать (из папки ML):
    python blur_plates.py            # YOLO (основная модель)
    python blur_plates.py --haar     # baseline: OpenCV Haar cascade
    python blur_plates.py --conf 0.15

Фото кладём в ML/test_images (jpg / jpeg / png / webp).
Результаты: ML/outputs/<имя>_boxes.jpg (рамки) и <имя>_blur.jpg (размыто).
"""
import argparse
import os
import time
import zipfile
from pathlib import Path

# Скачивать модель обычным способом (xet-загрузка однажды оборвала файл)
os.environ["HF_HUB_DISABLE_XET"] = "1"

import cv2

HERE = Path(__file__).parent
IN_DIR = HERE / "test_images"
OUT_DIR = HERE / "outputs"
EXTS = {".jpg", ".jpeg", ".png", ".webp"}

# Готовые YOLOv8-модели номеров на Hugging Face. Пробуем по очереди, пока одна не загрузится.
# (AZIIIIIIIIZ/License-plate-detection убрали: файл на HF битый)
CANDIDATES = [
    ("Murd0ck/LicensePlateDetector_YOLOv8n", "best.pt"),
    ("Koushim/yolov8-license-plate-detection", "best.pt"),
]


def load_yolo():
    from huggingface_hub import hf_hub_download
    from ultralytics import YOLO

    for repo, fname in CANDIDATES:
        try:
            folder = HERE / "weights" / repo.replace("/", "__")
            path = hf_hub_download(repo_id=repo, filename=fname, local_dir=folder)
            if not zipfile.is_zipfile(path):  # .pt — это zip; не открывается = битый файл
                print(f"{repo}: файл битый, пробую следующую модель")
                continue
            model = YOLO(path)
            print(f"Загружена модель: {repo}")
            return model
        except Exception as e:
            print(f"{repo}: не получилось ({type(e).__name__}: {e}), пробую следующую")
    raise SystemExit("Ни одна модель не загрузилась. Скинь вывод в чат.")


def detect_yolo(model, img, conf):
    """Возвращает список рамок (x1, y1, x2, y2, уверенность)."""
    res = model.predict(img, conf=conf, verbose=False)[0]
    boxes = []
    for xyxy, c in zip(res.boxes.xyxy.cpu().numpy(), res.boxes.conf.cpu().numpy()):
        x1, y1, x2, y2 = xyxy.astype(int)
        boxes.append((x1, y1, x2, y2, float(c)))
    return boxes


def detect_haar(cascade, img):
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    rects = cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=4, minSize=(30, 10))
    return [(x, y, x + w, y + h, 1.0) for (x, y, w, h) in rects]


def blur_boxes(img, boxes, pad=0.15):
    """Расширяем рамку на 15% (запас) и размываем этот кусок."""
    h, w = img.shape[:2]
    out = img.copy()
    for x1, y1, x2, y2, _ in boxes:
        dx, dy = int((x2 - x1) * pad), int((y2 - y1) * pad)
        x1, y1 = max(0, x1 - dx), max(0, y1 - dy)
        x2, y2 = min(w, x2 + dx), min(h, y2 + dy)
        roi = out[y1:y2, x1:x2]
        if roi.size == 0:
            continue
        k = max(15, (min(roi.shape[:2]) // 2) * 2 + 1)  # размер ядра должен быть нечётным
        out[y1:y2, x1:x2] = cv2.GaussianBlur(roi, (k, k), 0)
    return out


def draw_boxes(img, boxes):
    out = img.copy()
    for x1, y1, x2, y2, c in boxes:
        cv2.rectangle(out, (x1, y1), (x2, y2), (0, 0, 255), 3)
        cv2.putText(out, f"{c:.2f}", (x1, max(20, y1 - 8)), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--haar", action="store_true", help="использовать OpenCV Haar вместо YOLO")
    ap.add_argument("--conf", type=float, default=0.25, help="порог уверенности YOLO (ниже = больше recall)")
    ap.add_argument("--input", default=str(IN_DIR), help="папка с фото (по умолчанию test_images)")
    ap.add_argument("--output", default=None, help="папка для результатов (по умолчанию outputs_<имя входной папки>)")
    args = ap.parse_args()

    in_dir = Path(args.input)
    if not in_dir.is_absolute():
        in_dir = HERE / in_dir
    out_dir = Path(args.output) if args.output else HERE / f"outputs_{in_dir.name}"
    out_dir.mkdir(exist_ok=True)

    all_files = sorted(p for p in in_dir.iterdir() if p.is_file() and not p.name.startswith("."))
    heic = [p.name for p in all_files if p.suffix.lower() in {".heic", ".heif"}]
    if heic:
        print(f"Пропускаю {len(heic)} HEIC-фото (OpenCV их не читает). Сохрани их как JPG.")
    files = [p for p in all_files if p.suffix.lower() in EXTS]
    if not files:
        print(f"Нет фото в {in_dir}. Положи туда jpg/png.")
        return

    if args.haar:
        name = "haar"
        cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_russian_plate_number.xml")
        detect = lambda img: detect_haar(cascade, img)
    else:
        name = "yolo"
        model = load_yolo()
        detect = lambda img: detect_yolo(model, img, args.conf)

    print(f"Модель: {name} | фото: {len(files)}")
    print(f"{'файл':30} {'номеров':>8} {'макс.conf':>10} {'мс':>7}")
    times, found = [], []
    for p in files:
        img = cv2.imread(str(p))
        if img is None:
            print(f"{p.name:30} не открылось (HEIC? сохрани как JPG)")
            continue
        t0 = time.perf_counter()
        boxes = detect(img)
        ms = (time.perf_counter() - t0) * 1000
        times.append(ms)

        cv2.imwrite(str(out_dir / f"{p.stem}_{name}_boxes.jpg"), draw_boxes(img, boxes))
        # cv2.imwrite не сохраняет EXIF, поэтому GPS из оригинала сюда не попадает
        cv2.imwrite(str(out_dir / f"{p.stem}_{name}_blur.jpg"), blur_boxes(img, boxes))

        found.append(len(boxes) > 0)
        max_c = max((b[4] for b in boxes), default=0)
        print(f"{p.name:30} {len(boxes):>8} {max_c:>10.2f} {ms:>7.0f}")

    if found:
        print(f"\nФото, где найден хотя бы один номер: {sum(found)} из {len(found)}")
    if times:
        # первое фото медленнее (модель "прогревается"), поэтому считаем без него
        avg = sum(times[1:]) / max(1, len(times) - 1) if len(times) > 1 else times[0]
        print(f"\nСреднее время на фото: {avg:.0f} мс. Результаты в {out_dir}")


if __name__ == "__main__":
    main()
