"""La librería real de Supabase contra un servidor HTTP falso (sin red).

Comprueba lo que el mock da por supuesto: qué cabeceras se envían y que las
llamadas de Auth que usa la app existen y se entienden.
"""

import json
import logging
import time

import httpx
import pytest
from supabase import ClientOptions, create_client

USUARIO = {
    "id": "00000000-0000-4000-8000-000000000001",
    "aud": "authenticated",
    "email": "ana@example.com",
    "app_metadata": {},
    "user_metadata": {},
    "created_at": "2026-01-01T00:00:00Z",
}


@pytest.fixture
def peticiones():
    return []


@pytest.fixture
def real(app, peticiones):
    """La app con la librería real; devuelve un navegador."""

    def responder(peticion):
        peticiones.append(peticion)
        ruta = peticion.url.path
        if ruta == "/auth/v1/token":
            numero = len(peticiones)
            return httpx.Response(
                200,
                json={
                    "access_token": f"jwt-{numero}",
                    "refresh_token": f"refresco-{numero}",
                    "expires_in": 3600,
                    "expires_at": int(time.time()) + 3600,
                    "token_type": "bearer",
                    "user": USUARIO,
                },
            )
        if ruta == "/auth/v1/logout":
            return httpx.Response(204)
        if ruta == "/rest/v1/rpc/login_intento":
            return httpx.Response(200, json=41)
        if ruta.startswith("/rest/v1/rpc/"):
            return httpx.Response(204)
        if ruta == "/rest/v1/personal":
            return httpx.Response(200, json=[{"user_id": USUARIO["id"]}])
        return httpx.Response(200, json=[])

    def crear(url, key, options):
        options = ClientOptions(
            auto_refresh_token=False,
            persist_session=False,
            httpx_client=httpx.Client(transport=httpx.MockTransport(responder)),
        )
        return create_client(url, key, options=options)

    app.config["SUPABASE_FACTORY"] = crear
    cliente = app.test_client()
    cliente.environ_base["wsgi.url_scheme"] = "https"
    return cliente


def entrar(cliente):
    return cliente.post(
        "/login", data={"email": "ana@example.com", "password": "cualquiera"}
    )


def test_login_envia_la_clave_y_el_token_del_usuario(real, peticiones):
    assert entrar(real).status_code == 302

    intento, login, personal, acierto = peticiones
    assert intento.url.path == "/rest/v1/rpc/login_intento"
    assert acierto.url.path == "/rest/v1/rpc/login_acierto"
    clave = json.loads(intento.content)["p_clave"]
    assert json.loads(acierto.content) == {"p_clave": clave}
    assert intento.headers["authorization"] == "Bearer sb_publishable_prueba"
    assert json.loads(login.content)["email"] == "ana@example.com"
    assert login.headers["apikey"] == "sb_publishable_prueba"
    assert personal.headers["apikey"] == "sb_publishable_prueba"
    assert personal.headers["authorization"] == "Bearer jwt-2"


def test_busqueda_estado_orden_y_pagina(real, peticiones):
    entrar(real)
    peticiones.clear()

    real.post("/", data={"q": 'a,"b)', "estado": "activo", "pagina": "2"})

    (consulta,) = [p for p in peticiones if "or" in p.url.params]
    parametros = consulta.url.params
    assert parametros["or"].startswith('(nombre.ilike."%a,\\"b)%",email.ilike.')
    assert 'nombres_mascotas.ilike."%a,\\"b)%"' in parametros["or"]
    assert parametros["select"] == "*,mascotas(nombre)"
    assert parametros["estado"] == "eq.activo"
    assert parametros.get_list("order") == ["creado_en.desc,nombre.asc"]
    assert (parametros["offset"], parametros["limit"]) == ("20", "21")


def test_correo_repetido_con_la_respuesta_de_postgrest(app, real, monkeypatch):
    entrar(real)
    enviar = httpx.MockTransport.handle_request

    def rechazar_altas(transporte, peticion):
        if peticion.url.path == "/rest/v1/clientes":
            return httpx.Response(
                409, json={"code": "23505", "message": "duplicate key"}
            )
        return enviar(transporte, peticion)

    monkeypatch.setattr(httpx.MockTransport, "handle_request", rechazar_altas)

    respuesta = real.post(
        "/clientes/nuevo",
        data={"nombre": "Repe", "email": "repe@example.com", "estado": "lead"},
    )

    assert respuesta.status_code == 200
    assert "Ya existe un cliente con ese correo." in respuesta.text


def test_el_panel_lee_el_total_de_postgrest(real, monkeypatch):
    entrar(real)
    enviar = httpx.MockTransport.handle_request

    def con_total(transporte, peticion):
        if "count=exact" in peticion.headers.get("prefer", ""):
            return httpx.Response(206, json=[], headers={"content-range": "0-0/37"})
        return enviar(transporte, peticion)

    monkeypatch.setattr(httpx.MockTransport, "handle_request", con_total)

    assert real.get("/").text.count("<dd>37</dd>") == 5


def test_renovacion_y_logout(real, peticiones):
    entrar(real)
    with real.session_transaction() as sesion:
        sesion["expira_en"] = 0
    peticiones.clear()

    real.get("/")
    real.post("/logout")

    renovacion, salida = peticiones[0], peticiones[-1]
    assert renovacion.url.params["grant_type"] == "refresh_token"
    assert salida.url.path == "/auth/v1/logout"
    assert salida.url.params["scope"] == "local"
    assert salida.headers["authorization"].startswith("Bearer jwt-")


def test_la_busqueda_no_queda_en_los_registros(real, peticiones, caplog):
    entrar(real)
    peticiones.clear()

    with caplog.at_level(logging.DEBUG):
        real.post("/", data={"q": "Lucía"})

    assert any("Lucía" in p.url.params.get("or", "") for p in peticiones)
    assert "Lucía" not in caplog.text
    assert "Luc%C3%ADa" not in caplog.text
