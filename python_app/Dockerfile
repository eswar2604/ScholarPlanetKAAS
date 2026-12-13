FROM python:3.12-slim

WORKDIR /app

# System dependencies for MoviePy/FFmpeg video rendering and soundfile
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    libsndfile1 \
    fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN mkdir -p /data
ENV KAAS_DB_PATH=/data/spkaas.db
ENV PYTHONUNBUFFERED=1

EXPOSE 8501 8000
