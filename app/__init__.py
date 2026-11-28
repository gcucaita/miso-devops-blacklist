
from flask import Flask, jsonify, request
from flask_restful import Api

from app.config import Config
from app.extensions import db, jwt
from app.version import APP_VERSION

try:  # El agente solo está activo si la app corre con newrelic-admin.
    import newrelic.agent as newrelic_agent
except ImportError:  # pragma: no cover
    newrelic_agent = None


class RespuestaHTTPError(Exception):
    """Error de aplicación (respuesta 4xx/5xx) reportado a New Relic."""


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    db.init_app(app)
    jwt.init_app(app)

    from app import models

    from app.resources.blacklist_resource import (
        BlacklistResource,
        BlacklistQueryResource
    )

    api = Api(app)

    api.add_resource(
        BlacklistResource,
        "/blacklists"
    )

    api.add_resource(
        BlacklistQueryResource,
        "/blacklists/<string:email>"
    )

    @app.after_request
    def reportar_errores_a_new_relic(response):
        """Registra en New Relic las respuestas de error (Entrega 4).

        La API devuelve 400/401/409/415 como respuestas normales (sin lanzar
        excepción), así que el agente no las vería como errores. Aquí se
        reportan explícitamente con el código HTTP y la ruta (sin el correo)
        para que aparezcan en Errors Inbox y en la tasa de errores.
        """
        if newrelic_agent and response.status_code >= 400 and response.status_code != 404:
            ruta = request.url_rule.rule if request.url_rule else "sin-ruta"
            try:
                raise RespuestaHTTPError(
                    f"HTTP {response.status_code} en {request.method} {ruta}")
            except RespuestaHTTPError:
                newrelic_agent.notice_error(attributes={
                    "http.statusCode": response.status_code,
                    "http.route": ruta,
                })
        return response

    @app.route("/health", methods=["GET"])
    def health():
        return jsonify({
            "status": "healthy",
            "service": "blacklist-microservice",
            "version": APP_VERSION
        }), 200

    @app.cli.command("init-db")
    def init_db():
        db.create_all()
        print("Database tables created successfully.")

    return app
