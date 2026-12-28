"""La búsqueda va por POST: lo buscado nunca aparece en una dirección."""

import re

BUSCADO = "persona@example.com"


def direcciones(pagina):
    """Todo lo que el navegador puede pedir desde la página."""
    return re.findall(r'(?:href|action)="([^"]*)"', pagina.text)


def test_sin_sesion_no_se_guarda_lo_buscado_en_next(client):
    respuesta = client.get("/", query_string={"q": BUSCADO})

    assert respuesta.location == "/login?next=/"


def test_una_direccion_con_busqueda_vuelve_a_la_lista(logueado, supabase):
    supabase.clientes_creados.clear()

    respuesta = logueado.get("/", query_string={"q": BUSCADO})

    assert respuesta.location == "/"
    assert supabase.clientes_creados == []  # ni siquiera se busca


def test_ni_la_lista_ni_la_paginacion_llevan_lo_buscado(logueado, supabase):
    for _ in range(21):
        supabase.crear_fila_cliente(empresa=BUSCADO)

    primera = logueado.post("/", data={"q": BUSCADO})
    segunda = logueado.post("/", data={"q": BUSCADO, "pagina": "2"})

    assert primera.text.count(">Cliente 0") == 20
    assert segunda.text.count(">Cliente 0") == 1
    assert 'name="pagina" value="2"' in primera.text
    assert 'name="pagina" value="1"' in segunda.text
    assert 'method="get"' not in primera.text
    for direccion in direcciones(primera) + direcciones(segunda):
        assert "persona" not in direccion
        assert "?" not in direccion


def test_buscar_sin_csrf_se_rechaza(app, logueado, supabase):
    app.config["WTF_CSRF_ENABLED"] = True
    supabase.clientes_creados.clear()

    respuesta = logueado.post("/", data={"q": BUSCADO})

    assert respuesta.location == "/"
    assert supabase.clientes_creados == []
    assert "La búsqueda había caducado" in logueado.get("/").text


def test_buscar_con_el_token_de_la_pagina(app, logueado, supabase):
    app.config["WTF_CSRF_ENABLED"] = True
    supabase.crear_fila_cliente(nombre="Lucía Ferrer")
    token = re.search(r'name="csrf_token" value="([^"]+)"', logueado.get("/").text)[1]

    respuesta = logueado.post(
        "/",
        data={"q": "lucía", "csrf_token": token},
        headers={"Referer": "https://localhost/"},
    )

    assert respuesta.status_code == 200
    assert "Lucía Ferrer" in respuesta.text
