FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
RUN pip install pyzmq==26.2.0
COPY pont.py index.html ./
RUN useradd --system --create-home --uid 10001 mainsage
USER mainsage
EXPOSE 8090
CMD ["python", "pont.py"]
