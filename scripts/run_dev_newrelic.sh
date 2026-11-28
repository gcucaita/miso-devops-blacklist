#!/usr/bin/env bash
# Ambiente de DESARROLLO con New Relic (Entrega 4, paso 2).
#
# Corre la API en tu máquina con el agente de New Relic, usando SQLite local.
# Los eventos llegan a New Relic con el nombre "blacklist-api-dev", separados
# de los de AWS Fargate ("blacklist-api-cloud").
#
# Requisitos (una sola vez):
#   python3.12 -m venv .venv && source .venv/bin/activate
#   pip install -r requirements.txt
#   cp .env.example .env      # y pega tu NEW_RELIC_LICENSE_KEY en .env
#
# Uso:
#   ./scripts/run_dev_newrelic.sh            # API en http://127.0.0.1:8000
set -euo pipefail
cd "$(dirname "$0")/.."

if [ ! -f .env ]; then
  echo "Falta .env (cópialo de .env.example y pon tu licencia de New Relic)." >&2
  exit 1
fi

set -a; source .env; set +a

if [ -z "${NEW_RELIC_LICENSE_KEY:-}" ]; then
  echo "NEW_RELIC_LICENSE_KEY está vacía en .env: el agente no reportará." >&2
  exit 1
fi

export NEW_RELIC_APP_NAME="${NEW_RELIC_APP_NAME:-blacklist-api-dev}"
export NEW_RELIC_DISTRIBUTED_TRACING_ENABLED=true
export NEW_RELIC_APPLICATION_LOGGING_FORWARDING_ENABLED=true
export NEW_RELIC_LOG=stderr

# Crea las tablas en la base SQLite local si no existen.
flask --app application init-db

exec newrelic-admin run-program gunicorn --bind 127.0.0.1:8000 \
  --workers 2 --threads 2 application:application
