FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*
COPY acquisition/requirements.txt acquisition/requirements.txt
RUN pip install -r acquisition/requirements.txt
COPY acquisition/ acquisition/
COPY mainsage_logs/ mainsage_logs/
RUN useradd --system --uid 10001 mainsage
USER mainsage
CMD ["python", "-m", "acquisition"]
