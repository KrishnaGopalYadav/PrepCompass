FROM python:3.12-slim

# Railway staging backend image. Build context is the repository root.
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr postgresql-client \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/app ./app
COPY backend/tests ./tests
COPY backend/scripts ./scripts
COPY data/catalogs /data/catalogs
COPY data/study_materials /data/study_materials

# Validate the actual runtime loader in the exact Dockerfile Railway builds.
# This fails the image build if the manifest, taxonomy, catalogue or any note is absent.
RUN python -c "from app.original_materials import load_original_materials; items = load_original_materials(); print('Validated original materials:', len(items)); assert items"

EXPOSE 8000

# The supervisor starts the API, one scheduler and one worker against the
# same Railway volume. Keep this image single-replica in staging.
CMD ["python", "-m", "app.staging_supervisor"]
