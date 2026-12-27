import os

import pytest

# Se fijan antes de importar la app. Sobrescriben el entorno real para que los
# tests nunca puedan conectarse a un proyecto Supabase de verdad.
os.environ.update(
    SUPABASE_URL="https://ejemplo.supabase.co",
    SUPABASE_KEY="sb_publishable_prueba",
    FLASK_SECRET_KEY="clave-de-prueba",
    COOKIE_SECURE="true",
)


@pytest.fixture
def app():
    from app import create_app

    aplicacion = create_app()
    aplicacion.config["TESTING"] = True
    return aplicacion


@pytest.fixture
def client(app):
    return app.test_client()
