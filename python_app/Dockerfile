FROM python:3.12-slim

WORKDIR /app

# English text recognition for scanned PDFs. Fonts and FFmpeg come with the app and its Python packages.
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN mkdir -p /data
ENV KAAS_DB_PATH=/data/spkaas.db
ENV PYTHONUNBUFFERED=1

EXPOSE 8501 8000
CMD ["uvicorn", "web:app", "--host", "0.0.0.0", "--port", "8501"]
