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
# Fail the image build rather than shipping a backend that cannot serve original notes.
RUN test -s /data/study_materials/manifest.json \
    && test -s /data/catalogs/gs_topic_taxonomy.json \
    && test -s /data/catalogs/base_material_catalog.json
RUN mkdir -p /app/data/backups
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
