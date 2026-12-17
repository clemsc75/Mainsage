FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*
COPY acquisition/requirements.txt acquisition/requirements.txt
RUN pip install -r acquisition/requirements.txt
# MediaPipe télécharge son modèle au premier appel dans site-packages : on le fait à la construction
# (l'utilisateur non-root ne peut pas écrire à l'exécution et le conteneur peut être sans accès Internet).
RUN python -c "import mediapipe as mp; mp.solutions.pose.Pose(model_complexity=0)"
COPY acquisition/ acquisition/
# Client ONVIF (pan/tilt) chargé par chemin depuis tools/ : sans lui l'acquisition plante dès que ACQ_ONVIF_HOST est défini.
COPY tools/wansview-hotspot/outils/onvif-camera.py tools/wansview-hotspot/outils/onvif-camera.py
COPY mainsage_logs/ mainsage_logs/
RUN useradd --system --create-home --uid 10001 mainsage
USER mainsage
CMD ["python", "-m", "acquisition"]
