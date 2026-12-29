import os

import pytest

# Se fijan antes de importar la app. Sobrescriben el entorno real para que los
# tests nunca puedan conectarse a un proyecto Supabase de verdad.
os.environ.update(
    SUPABASE_URL="https://ejemplo.supabase.co",
    SUPABASE_KEY="sb_publishable_prueba",
    FLASK_SECRET_KEY="prueba-prueba-prueba-prueba-prueba",
    COOKIE_SECURE="true",
    PROXY_DE_CONFIANZA="false",
    RIESGO_URL="",  # ningún test llama a la API de riesgo de verdad
    RIESGO_TOKEN="",
)

from fake_supabase import CLAVE, FakeSupabase


@pytest.fixture
def supabase():
    return FakeSupabase()


@pytest.fixture
def app(supabase):
    from app import create_app

    aplicacion = create_app()
    aplicacion.config.update(
        TESTING=True,
        WTF_CSRF_ENABLED=False,
        SUPABASE_FACTORY=supabase.factory,
    )
    return aplicacion


@pytest.fixture
def client(app):
    """Navegador sin sesión. Usa https porque la cookie es Secure."""
    cliente = app.test_client()
    cliente.environ_base["wsgi.url_scheme"] = "https"
    return cliente


@pytest.fixture
def logueado(client):
    """Navegador con la sesión de una persona del personal."""
    client.post("/login", data={"email": "ana@example.com", "password": CLAVE})
    return client
