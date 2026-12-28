import json
from pathlib import Path

import pytest

RAIZ = Path(__file__).parent.parent


def comprobar(respuesta):
    csp = respuesta.headers["Content-Security-Policy"]
    assert "default-src 'none'" in csp
    assert "style-src 'self'" in csp
    assert "frame-ancestors 'none'" in csp
    assert "unsafe-inline" not in csp
    assert "unsafe-eval" not in csp
    assert respuesta.headers["X-Frame-Options"] == "DENY"
    assert respuesta.headers["X-Content-Type-Options"] == "nosniff"


@pytest.mark.parametrize(
    "ruta", ["/login", "/", "/salud", "/no-existe", "/css/huellas.css"]
)
def test_cabeceras_sin_sesion(client, ruta):
    comprobar(client.get(ruta))


@pytest.mark.parametrize("ruta", ["/", "/clientes/nuevo"])
def test_cabeceras_con_sesion(logueado, ruta):
    comprobar(logueado.get(ruta))


def test_cabeceras_en_el_error_de_csrf(app, client):
    app.config["WTF_CSRF_ENABLED"] = True

    comprobar(client.post("/login"))


@pytest.mark.parametrize(
    "plantilla", sorted((RAIZ / "templates").glob("*.html")), ids=lambda p: p.name
)
def test_plantillas_sin_estilos_ni_scripts_en_linea(plantilla):
    """La CSP los bloquearía en el navegador."""
    html = plantilla.read_text(encoding="utf-8").lower()

    assert " style=" not in html
    assert "<style" not in html
    assert "<script" not in html


@pytest.mark.parametrize("ruta", ["/login", "/css/huellas.css", "/no-existe"])
def test_referrer_permisos_y_hsts_fuera_de_vercel(client, monkeypatch, ruta):
    monkeypatch.delenv("VERCEL", raising=False)

    cabeceras = client.get(ruta).headers

    # `no-referrer` rompería la comprobación CSRF en HTTPS.
    assert cabeceras["Referrer-Policy"] == "same-origin"
    assert "camera=()" in cabeceras["Permissions-Policy"]
    assert cabeceras["Strict-Transport-Security"] == "max-age=63072000"


def test_en_vercel_no_se_repite_hsts(client, monkeypatch):
    monkeypatch.setenv("VERCEL", "1")

    cabeceras = client.get("/login").headers

    assert "Strict-Transport-Security" not in cabeceras
    assert cabeceras["Referrer-Policy"] == "same-origin"


def test_vercel_envia_nosniff_en_los_estaticos():
    config = json.loads((RAIZ / "vercel.json").read_text(encoding="utf-8"))

    (regla,) = config["headers"]
    assert regla["source"] == "/(css|img)/(.*)"
    assert {"key": "X-Content-Type-Options", "value": "nosniff"} in regla["headers"]
