"""Tope de tamaño de lo que se envía."""

import pytest

ENORME = {"email": "ana@example.com", "password": "x" * 100_000}


@pytest.mark.parametrize("con_csrf", [False, True])
def test_un_envio_enorme_se_rechaza_con_una_pagina_clara(app, client, con_csrf):
    app.config["WTF_CSRF_ENABLED"] = con_csrf

    respuesta = client.post("/login", data=ENORME)

    assert respuesta.status_code == 413
    assert "Lo que has enviado es demasiado grande" in respuesta.text


def test_la_nota_mas_larga_cabe(logueado, supabase):
    cliente = supabase.crear_fila_cliente()

    # El carácter que más ocupa al enviarse: 12 bytes cada uno.
    logueado.post(f"/clientes/{cliente['id']}", data={"texto": "🐶" * 2000})

    assert len(supabase.tablas["notas"]) == 1
