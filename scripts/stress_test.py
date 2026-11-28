"""Prueba de estrés para la Entrega 4 (Monitoreo continuo con New Relic).

Lanza peticiones concurrentes contra la API desplegada (o local) durante un
tiempo fijo, mezclando escenarios para que New Relic tenga datos de:
  - tiempo de respuesta de los servicios (POST y GET /blacklists)
  - tiempo de respuesta de la base de datos (INSERT y SELECT en PostgreSQL)
  - Apdex (la carga sube el tiempo de respuesta)
  - errores a nivel de aplicación (400 datos inválidos, 401 sin token,
    409 correo duplicado)

Al terminar imprime un resumen (peticiones, códigos HTTP, latencia p50/p95/p99)
que sirve de evidencia para el documento, y guarda cada petición en un CSV.

Uso:
    pip install requests
    export TOKEN="<JWT generado con scripts/generate_token.py>"
    python scripts/stress_test.py http://blacklist-alb-...elb.amazonaws.com \
        --usuarios 20 --segundos 300

Opciones:
    --usuarios   hilos concurrentes (default 20)
    --segundos   duración de la prueba (default 180)
    --errores    fracción de peticiones con error intencional (default 0.15)
"""
import argparse
import csv
import os
import random
import statistics
import threading
import time
import uuid
from collections import Counter
from datetime import datetime

import requests

parser = argparse.ArgumentParser(description="Prueba de estrés API Blacklist")
parser.add_argument("url", help="URL base, p. ej. http://mi-alb.amazonaws.com")
parser.add_argument("--usuarios", type=int, default=20)
parser.add_argument("--segundos", type=int, default=180)
parser.add_argument("--errores", type=float, default=0.15)
args = parser.parse_args()

BASE = args.url.rstrip("/")
TOKEN = os.getenv("TOKEN")
if not TOKEN:
    raise SystemExit("Define la variable de entorno TOKEN con un JWT válido.")

AUTH = {"Authorization": f"Bearer {TOKEN}"}
APP_UUID = str(uuid.uuid4())
FIN = time.time() + args.segundos
ARCHIVO = f"stress_{datetime.now():%Y%m%d_%H%M%S}.csv"

lock = threading.Lock()
registros = []          # (timestamp, escenario, status, ms)
creados = []            # correos ya registrados (para GET y duplicados)


def nuevo_correo():
    return f"stress-{uuid.uuid4().hex[:12]}@prueba-e4.com"


def escenario_ok(s):
    """POST de un correo nuevo o GET de uno existente (camino feliz)."""
    if creados and random.random() < 0.5:
        email = random.choice(creados)
        return "GET existente", s.get(f"{BASE}/blacklists/{email}", headers=AUTH, timeout=10)
    if random.random() < 0.15:
        return "GET inexistente", s.get(f"{BASE}/blacklists/{nuevo_correo()}", headers=AUTH, timeout=10)
    email = nuevo_correo()
    r = s.post(f"{BASE}/blacklists", headers=AUTH, timeout=10, json={
        "email": email, "app_uuid": APP_UUID, "blocked_reason": "Prueba de estrés E4"})
    if r.status_code == 201:
        with lock:
            creados.append(email)
    return "POST nuevo", r


def escenario_error(s):
    """Errores intencionales que New Relic registra a nivel de aplicación."""
    tipo = random.choice(["invalido", "sin_token", "duplicado"])
    if tipo == "invalido":
        return "POST invalido (400)", s.post(f"{BASE}/blacklists", headers=AUTH, timeout=10,
                                             json={"email": "no-es-correo", "app_uuid": "x"})
    if tipo == "sin_token":
        return "GET sin token (401)", s.get(f"{BASE}/blacklists/{nuevo_correo()}", timeout=10)
    email = random.choice(creados) if creados else nuevo_correo()
    return "POST duplicado (409)", s.post(f"{BASE}/blacklists", headers=AUTH, timeout=10, json={
        "email": email, "app_uuid": APP_UUID, "blocked_reason": "Duplicado intencional"})


def usuario():
    s = requests.Session()
    while time.time() < FIN:
        t0 = time.time()
        try:
            fn = escenario_error if random.random() < args.errores else escenario_ok
            nombre, r = fn(s)
            status = str(r.status_code)
        except requests.RequestException as e:
            nombre, status = "excepcion", type(e).__name__
        ms = (time.time() - t0) * 1000
        with lock:
            registros.append((datetime.now().isoformat(timespec="milliseconds"), nombre, status, round(ms, 1)))


print(f"Prueba de estrés contra {BASE}: {args.usuarios} usuarios, {args.segundos} s "
      f"({args.errores:.0%} errores intencionales)")
inicio = time.time()
hilos = [threading.Thread(target=usuario, daemon=True) for _ in range(args.usuarios)]
for h in hilos:
    h.start()
try:
    while any(h.is_alive() for h in hilos):
        time.sleep(5)
        with lock:
            n = len(registros)
        print(f"  {int(time.time() - inicio):4d} s  {n} peticiones")
except KeyboardInterrupt:
    print("Interrumpida por el usuario.")
    FIN = 0

duracion = time.time() - inicio
with open(ARCHIVO, "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["timestamp", "escenario", "status", "ms"])
    w.writerows(registros)

lat = sorted(r[3] for r in registros)


def pct(p):
    return lat[min(len(lat) - 1, int(len(lat) * p))] if lat else 0


print("\n===== Resumen =====")
print(f"Peticiones: {len(registros)} en {duracion:.0f} s  ({len(registros) / duracion:.1f} req/s)")
print(f"Latencia ms  promedio {statistics.mean(lat) if lat else 0:.0f}  "
      f"p50 {pct(0.50):.0f}  p95 {pct(0.95):.0f}  p99 {pct(0.99):.0f}  máx {lat[-1] if lat else 0:.0f}")
print("Códigos HTTP:", dict(Counter(r[2] for r in registros).most_common()))
print("Escenarios:  ", dict(Counter(r[1] for r in registros).most_common()))
print(f"Detalle guardado en {ARCHIVO}")
