# Collecteur de logs : reçoit les lignes JSON de tous les blocs (stdlib Python uniquement).
FROM python:3.12-alpine
ENV PYTHONUNBUFFERED=1 MAINSAGE_LOG_DIR=/logs
WORKDIR /app
COPY mainsage_logs/ mainsage_logs/
EXPOSE 9880
HEALTHCHECK --interval=10s --timeout=3s --start-period=5s --retries=5 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:9880/health', timeout=2)" || exit 1
CMD ["python", "-m", "mainsage_logs.collecteur"]
