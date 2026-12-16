FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr postgresql-client && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app ./app
COPY backend/tests ./tests
COPY backend/scripts ./scripts
# Runtime loaders resolve first-party material and catalogue assets under /data.
COPY data/catalogs /data/catalogs
COPY data/study_materials /data/study_materials
# Validate the same loader used by the API, not just the presence of its files.
RUN python -c "from app.original_materials import load_original_materials; items = load_original_materials(); assert items, 'No first-party original materials loaded'"
RUN mkdir -p /app/data/backups
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
