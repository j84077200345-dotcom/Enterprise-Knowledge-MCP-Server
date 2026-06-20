# syntax=docker/dockerfile:1
FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# OpenCV（由 rapidocr / docling 間接相依）會動態連結這些 X11 / OpenGL 系統庫，
# 而 python:3.11-slim 預設沒有。缺了它們，OCR 在解析含圖片的文件時會以
# "libxcb.so.1: cannot open shared object file" 失敗，導致索引失敗。
RUN apt-get update && apt-get install -y --no-install-recommends \
        libgl1 \
        libglib2.0-0 \
        libxcb1 \
        libsm6 \
        libxext6 \
        libxrender1 \
    && rm -rf /var/lib/apt/lists/*

# Install dependencies first to leverage layer caching.
COPY pyproject.toml README.md ./
COPY app ./app
RUN pip install --upgrade pip && pip install .

EXPOSE 8000

# 以 shell form 啟動，讓平台（如 Zeabur）注入的 $PORT 生效；未提供時退回 8000。
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
