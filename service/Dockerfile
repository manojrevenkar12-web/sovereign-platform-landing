# The platform service and the in-cluster probe in one image: what the probe sees is what the service will see.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HAYSTACK_TELEMETRY_ENABLED=False HOME=/tmp DATA_DIR=/data
WORKDIR /app
COPY service/requirements.txt service/requirements.txt
RUN pip install --no-cache-dir -r service/requirements.txt
COPY landing landing
COPY service service
COPY config/platform.json config/platform.json
RUN useradd --uid 10001 --no-create-home app && mkdir -p /data && chown 10001 /data
USER 10001
EXPOSE 8080
CMD ["uvicorn", "service.app:app", "--host", "0.0.0.0", "--port", "8080"]
