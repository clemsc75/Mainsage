FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app/backend
RUN apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/*
COPY backend/requirements.txt .
RUN pip install -r requirements.txt
COPY backend/ .
COPY mainsage_logs/ /app/mainsage_logs/
RUN useradd --system --create-home --uid 10001 mainsage && mkdir /donnees && chown mainsage /donnees
USER mainsage
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=15s --retries=5 \
  CMD curl -fs http://localhost:8000/api/status || exit 1
# La base est créée et migrée au démarrage (Alembic).
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
