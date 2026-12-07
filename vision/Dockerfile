# Vision servisi: OpenCV + ONNX Runtime (CPU). Web imajında bunlar YOKTUR.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

# Önceden eğitilmiş model imaj oluşturulurken indirilir (git deposuna commit edilmez).
# YOLOX-S, Megvii, Apache-2.0: https://github.com/Megvii-BaseDetection/YOLOX
ARG MODEL_URL=https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_s.onnx
ARG MODEL_SHA256=c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063
COPY model_indir.py /tmp/model_indir.py
RUN python /tmp/model_indir.py "$MODEL_URL" "$MODEL_SHA256" /modeller/yolox_s.onnx

COPY *.py ./
RUN useradd -u 1000 -m vision && mkdir -p /veri/medya && chown -R vision /veri
USER vision

ENV MODEL_YOLU=/modeller/yolox_s.onnx
EXPOSE 8100
HEALTHCHECK --interval=15s --timeout=5s --retries=5 CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8100/saglik',timeout=4)"
CMD ["uvicorn", "servis:app", "--host", "0.0.0.0", "--port", "8100", "--workers", "1", "--timeout-keep-alive", "75"]
