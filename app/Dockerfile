# Web ve worker aynı imajı kullanır (OpenCV ve model dosyası YOK; görüntü işleme vision servisinde).
# Derleme bağlamı depo köküdür (surum = commit SHA'sı .git'ten okunur).

FROM python:3.12-slim AS surum
ARG GIT_SHA=""
COPY .git /src/.git
COPY app/surum_oku.py /src/surum_oku.py
RUN python /src/surum_oku.py /src/.git

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY app/requirements.txt .
RUN pip install -r requirements.txt
COPY app/ .
COPY --from=surum /SURUM /app/SURUM
# Windows CRLF satır sonlarına karşı: betiği LF yap
RUN sed -i "s/\r$//" /app/baslat.sh && useradd -u 1000 -m kavsak && mkdir -p /veri/medya && chown -R kavsak /veri && chmod +x /app/baslat.sh
USER kavsak
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=4s --retries=6 --start-period=20s \
  CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/canli',timeout=3)"
CMD ["sh", "/app/baslat.sh"]
