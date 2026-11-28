# Imagen base desde ECR Public: evita el límite de descargas de Docker Hub en CodeBuild
FROM public.ecr.aws/docker/library/python:3.12-slim

WORKDIR /app

# Agente APM de New Relic (Entrega 4). La licencia NO va en la imagen:
# ECS la inyecta como secreto (NEW_RELIC_LICENSE_KEY desde Parameter Store).
# Sin licencia el agente no reporta y la API funciona igual.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    NEW_RELIC_APP_NAME="blacklist-api" \
    NEW_RELIC_DISTRIBUTED_TRACING_ENABLED=true \
    NEW_RELIC_APPLICATION_LOGGING_ENABLED=true \
    NEW_RELIC_APPLICATION_LOGGING_FORWARDING_ENABLED=true \
    NEW_RELIC_LOG=stderr \
    NEW_RELIC_LOG_LEVEL=info

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000

# newrelic-admin envuelve a gunicorn para instrumentar Flask, SQLAlchemy y psycopg2.
CMD ["newrelic-admin", "run-program", "gunicorn", "--bind", "0.0.0.0:8000", "--workers", "2", "--threads", "2", "application:application"]
