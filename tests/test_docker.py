"""Comprobaciones del contenedor que no necesitan Docker."""

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def lineas(nombre):
    texto = (RAIZ / nombre).read_text(encoding="utf-8")
    return [linea.strip() for linea in texto.splitlines()]


def test_las_imagenes_base_van_fijadas_por_digest():
    bases = [linea for linea in lineas("Dockerfile") if linea.startswith("FROM ")]

    assert bases
    for base in bases:
        assert re.search(r"^FROM python:3\.12-slim@sha256:[0-9a-f]{64}\b", base)


def test_la_imagen_no_se_ejecuta_como_root():
    assert "USER 10001" in lineas("Dockerfile")


def test_dockerignore_excluye_todo_salvo_lo_permitido():
    reglas = [r for r in lineas(".dockerignore") if r and not r.startswith("#")]

    assert reglas[0] == "*"
    assert "**/.env*" in reglas
    assert {r for r in reglas if r.startswith("!")} == {
        "!requirements.txt",
        "!requirements-docker.txt",
        "!app.py",
        "!crm",
        "!templates",
        "!public",
    }


def test_compose_solo_publica_en_local():
    assert '- "127.0.0.1:${CRM_PORT:-8010}:8000"' in lineas("compose.yaml")


def test_gunicorn_no_llega_a_vercel():
    assert not any("gunicorn" in linea for linea in lineas("requirements.txt"))
    assert "-r requirements.txt" in lineas("requirements-docker.txt")
