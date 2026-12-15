# ML-сервис Safe Car для Hugging Face Spaces (Docker). HF ожидает порт 7860.
FROM python:3.11-slim

# libGL/glib нужны OpenCV; g++/cmake/libopencv-dev — для сборки C++ phash Влада (если папка phash/ есть)
RUN apt-get update && apt-get install -y --no-install-recommends \
        libgl1 libglib2.0-0 g++ cmake make libopencv-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# torch только CPU: без этого pip тянет CUDA-сборку на несколько ГБ
RUN pip install --no-cache-dir torch torchvision --index-url https://download.pytorch.org/whl/cpu
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# C++ phash: собираем, если Влад положил исходники в phash/; иначе работает фолбэк imagehash
RUN if [ -f phash/CMakeLists.txt ]; then \
        cmake -S phash -B /tmp/phash-build && cmake --build /tmp/phash-build -j && \
        cp /tmp/phash-build/phash ./phash.bin && rm -rf phash && mv phash.bin phash; \
    fi

# кэши — в /tmp: на HF контейнер работает не от root
ENV HF_HOME=/tmp/hf YOLO_CONFIG_DIR=/tmp/ultralytics HF_HUB_DISABLE_XET=1

# модель риска переобучаем внутри образа: joblib привязан к версии scikit-learn,
# а данные детерминированы (seed 42) — результат тот же, ~1 мин
RUN python make_synthetic.py && python train_risk.py

# веса YOLO скачиваем при сборке, чтобы старт был быстрым;
# weights/ — на запись: hf_hub_download пишет туда служебные файлы, а на HF мы не root
RUN python -c "import plates; plates.load_model()" && chmod -R a+rX /app && chmod -R a+rwX /app/weights

EXPOSE 7860
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "7860"]
