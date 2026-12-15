FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr postgresql-client && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app ./app
COPY backend/tests ./tests
COPY backend/scripts ./scripts
# Runtime loaders resolve data paths relative to /app (the repository root).
# Keep the legacy /data/catalogs copy for scripts that still consume that location.
COPY data/catalogs /app/data/catalogs
COPY data/catalogs /data/catalogs
COPY data/study_materials /app/data/study_materials
RUN mkdir -p /app/data/backups
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
