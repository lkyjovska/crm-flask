"""Punto de entrada: Vercel y `flask run` usan la variable `app`."""

from flask import Flask
from flask_wtf import CSRFProtect

from crm.config import cargar_config

csrf = CSRFProtect()


def create_app(config=None):
    app = Flask(__name__)
    app.config.from_mapping(cargar_config() if config is None else config)
    csrf.init_app(app)

    @app.get("/salud")
    def salud():
        return {"estado": "ok"}

    return app


app = create_app()
