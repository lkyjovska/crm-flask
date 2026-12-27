"""Contraste WCAG AA de las parejas de colores de huellas.css."""

import re
from pathlib import Path

import pytest

CSS = (Path(__file__).parent.parent / "public" / "css" / "huellas.css").read_text(
    encoding="utf-8"
)
COLORES = dict(re.findall(r"--([a-z-]+):\s*(#[0-9a-f]{6});", CSS))


def luminancia(color):
    canales = []
    for i in (1, 3, 5):
        c = int(color[i : i + 2], 16) / 255
        canales.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    r, g, b = canales
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contraste(a, b):
    claro, oscuro = sorted((luminancia(a), luminancia(b)), reverse=True)
    return (claro + 0.05) / (oscuro + 0.05)


@pytest.mark.parametrize(
    "texto, fondo",
    [
        ("blanco", "frambuesa"),
        ("blanco", "frambuesa-oscura"),
        ("menta-texto", "menta"),
        ("amarillo-texto", "amarillo"),
        ("rosa-texto", "rosa"),
        ("texto", "fondo"),
        ("texto", "blanco"),
        ("texto-suave", "fondo"),
        ("texto-suave", "blanco"),
        ("frambuesa", "fondo"),
        ("frambuesa", "blanco"),
        ("peligro", "blanco"),
        ("blanco", "peligro"),
    ],
)
def test_contraste_aa(texto, fondo):
    assert contraste(COLORES[texto], COLORES[fondo]) >= 4.5


def test_colores_pedidos():
    pedidos = {
        "frambuesa": "#c2185b", "menta": "#a8f0d4", "menta-texto": "#0b3d2c",
        "fondo": "#eafbf4", "amarillo": "#ffe08a", "amarillo-texto": "#453000",
        "rosa": "#ffb8cf", "rosa-texto": "#5a0f30", "texto": "#47102c",
    }
    assert {nombre: COLORES[nombre] for nombre in pedidos} == pedidos
