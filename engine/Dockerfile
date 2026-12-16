FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app/engine
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*
# PyTorch CPU seulement (pas de CUDA) ; on écarte les outils de test du fichier de dépendances.
COPY engine/requirements.txt .
RUN grep -v '^pytest' requirements.txt > run.txt \
    && pip install --extra-index-url https://download.pytorch.org/whl/cpu -r run.txt
# Modèles MediaPipe téléchargés à la construction (voir le Dockerfile d'acquisition).
RUN python -c "import mediapipe as mp; [mp.solutions.holistic.Holistic(model_complexity=c) for c in (0, 1)]"
COPY engine/ .
COPY mainsage_logs/ /app/mainsage_logs/
RUN useradd --system --create-home --uid 10001 mainsage
USER mainsage
EXPOSE 5555
ENTRYPOINT ["python", "-m", "lsf_engine.moteur"]
