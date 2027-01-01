FROM python:3.13-slim
# Local OCR reads most scans for free, so the vision model is only the last resort.
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-ben && rm -rf /var/lib/apt/lists/*
WORKDIR /srv
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY backend backend
COPY frontend frontend
WORKDIR /srv/backend
ENV OMP_THREAD_LIMIT=1
# One worker on purpose: a run's clock and cases live in one process. The database keeps the state.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
