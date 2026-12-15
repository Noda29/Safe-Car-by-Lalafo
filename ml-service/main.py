"""
ML-сервис Safe Car (внутренний, его вызывает Java-бэкенд).
Запуск:  uvicorn main:app --host 0.0.0.0 --port 8000
Документация и тест в браузере: http://localhost:8000/docs
"""
from typing import Literal, Optional

from fastapi import FastAPI, File, HTTPException, UploadFile
from pydantic import BaseModel, Field

import phash
import plates
import risk

MAX_BYTES = 10 * 1024 * 1024  # 10 МБ

app = FastAPI(title="Safe Car ML service")


@app.on_event("startup")
def startup():
    plates.load_model()  # грузим модель один раз при старте, а не на каждый запрос
    risk.load()          # нет risk_model.joblib -> работаем на правилах


@app.get("/ml/health")
def health():
    return {"status": "ok", "plates_model": plates.model_name(), "risk_model": risk.status(),
            "phash": phash.engine()}


@app.post("/ml/detect")
async def detect(file: UploadFile = File(...)):
    data = await file.read()  # фото держим только в памяти, на диск не пишем
    if len(data) > MAX_BYTES:
        raise HTTPException(status_code=413, detail="Файл больше 10 МБ")
    img = plates.decode_image(data)
    if img is None:
        raise HTTPException(status_code=400, detail="Файл не является изображением")
    return plates.detect(img)


class AssessIn(BaseModel):
    description: str = Field("", max_length=50000)  # длинные описания обрезаем, а не отклоняем
    price: Optional[float] = Field(None, ge=0)
    currency: Literal["KGS", "USD"] = "KGS"
    make: Optional[str] = None
    model: Optional[str] = None  # необязательно: если нет, ищем модель авто в тексте
    year: Optional[int] = Field(None, ge=1950, le=2030)
    photoDuplicate: bool = False


@app.post("/ml/assess")
def assess(item: AssessIn):
    data = item.model_dump()
    data["description"] = data["description"][:5000]
    return risk.assess(data)


@app.post("/ml/hash")
async def hash_photo(file: UploadFile = File(...)):
    data = await file.read()
    if len(data) > MAX_BYTES:
        raise HTTPException(status_code=413, detail="Файл больше 10 МБ")
    h = phash.phash(data)
    if h is None:
        raise HTTPException(status_code=400, detail="Файл не является изображением")
    return {"phash": h, "engine": phash.engine()}
