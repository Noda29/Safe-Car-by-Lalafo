"""
ML-сервис Safe Car (внутренний, его вызывает Java-бэкенд).
Запуск:  uvicorn main:app --host 0.0.0.0 --port 8000
Документация и тест в браузере: http://localhost:8000/docs
"""
from fastapi import FastAPI, File, HTTPException, UploadFile

import plates

MAX_BYTES = 10 * 1024 * 1024  # 10 МБ

app = FastAPI(title="Safe Car ML service")


@app.on_event("startup")
def startup():
    plates.load_model()  # грузим модель один раз при старте, а не на каждый запрос


@app.get("/ml/health")
def health():
    return {"status": "ok", "plates_model": plates.model_name(), "risk_model": "not_loaded"}


@app.post("/ml/detect")
async def detect(file: UploadFile = File(...)):
    data = await file.read()  # фото держим только в памяти, на диск не пишем
    if len(data) > MAX_BYTES:
        raise HTTPException(status_code=413, detail="Файл больше 10 МБ")
    img = plates.decode_image(data)
    if img is None:
        raise HTTPException(status_code=400, detail="Файл не является изображением")
    return plates.detect(img)


# Дальше по ТЗ: /ml/hash (C++ утилита Влада) и /ml/assess (модель риска)
