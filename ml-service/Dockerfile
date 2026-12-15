# ML-сервис Safe Car. Лёгкий образ: детекция номеров через onnxruntime, без torch.
# Railway/Render задают порт в $PORT; локально — 8000.
FROM python:3.11-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# C++ phash Влада (phash.cpp + CMakeLists.txt). Если сборка не удалась — образ всё равно собирается,
# а phash.py при старте проверяет бинарник и в случае проблем работает на imagehash.
# Выключить: --build-arg BUILD_CPP_PHASH=0. Хэши cpp и imagehash несовместимы — см. phash.py.
ARG BUILD_CPP_PHASH=1
RUN if [ "$BUILD_CPP_PHASH" = "1" ] && [ -f CMakeLists.txt ] && [ -f phash.cpp ]; then \
        apt-get update && apt-get install -y --no-install-recommends g++ cmake make libopencv-dev && \
        (cmake -S . -B /tmp/phash-build && cmake --build /tmp/phash-build -j && cp /tmp/phash-build/phash ./phash \
         || echo "C++ phash не собрался — будет imagehash") && \
        rm -rf /var/lib/apt/lists/* /tmp/phash-build; \
    fi

# модель риска переобучаем внутри образа: joblib привязан к версии scikit-learn,
# а данные детерминированы (seed 42) — результат тот же, ~1 мин
RUN python make_synthetic.py && python train_risk.py

ENV PORT=8000
EXPOSE 8000
CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT}"]
