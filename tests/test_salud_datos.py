"""/salud/datos y los registros de fallos, con la librería real y sin red."""

import logging
import socket

import httpx
import pytest
from supabase import ClientOptions, create_client

SECRETOS = ("ejemplo.supabase.co", "sb_publishable_prueba", "Lucía", "Luc%C3%ADa")
DENEGADO = {"code": "42501", "message": "permission denied for table clientes"}


@pytest.fixture
def supabase_falso(app):
    """Sustituye la red. `responder` decide qué contesta Supabase."""

    class Falso:
        def __init__(self):
            self.peticiones = []
            self.esperas = []
            self.responder = lambda peticion: httpx.Response(200, json=[])

    falso = Falso()

    def manejar(peticion):
        falso.peticiones.append(peticion)
        return falso.responder(peticion)

    def crear(url, key, options):
        falso.esperas.append(options.postgrest_client_timeout)
        opciones = ClientOptions(
            auto_refresh_token=False,
            persist_session=False,
            httpx_client=httpx.Client(transport=httpx.MockTransport(manejar)),
        )
        return create_client(url, key, options=opciones)

    app.config["SUPABASE_FACTORY"] = crear
    return falso


def fallo_de_red(clase, origen):
    def responder(peticion):
        mensaje = f"{peticion.url} sb_publishable_prueba Lucía"
        raise clase(mensaje, request=peticion) from origen(mensaje)

    return responder


FALLOS = [
    (httpx.ConnectError, socket.gaierror),
    (httpx.ReadTimeout, TimeoutError),
]


@pytest.mark.parametrize(
    "respuesta",
    [httpx.Response(200, json=[]), httpx.Response(401, json=DENEGADO)],
)
def test_responde_200_si_la_base_de_datos_contesta(client, supabase_falso, respuesta):
    supabase_falso.responder = lambda peticion: respuesta

    salida = client.get("/salud/datos")

    assert (salida.status_code, salida.get_json()) == (200, {"estado": "ok"})


def test_consulta_minima_anonima_y_sin_datos_en_la_respuesta(client, supabase_falso):
    supabase_falso.responder = lambda p: httpx.Response(200, json=[{"id": "secreto"}])

    salida = client.get("/salud/datos")

    assert salida.get_json() == {"estado": "ok"}
    assert "Set-Cookie" not in salida.headers
    assert salida.headers["Cache-Control"] == "no-store"
    (peticion,) = supabase_falso.peticiones
    assert peticion.url.path == "/rest/v1/clientes"
    assert dict(peticion.url.params) == {"select": "id", "limit": "1"}
    assert peticion.headers["authorization"] == "Bearer sb_publishable_prueba"
    assert supabase_falso.esperas == [3]


@pytest.mark.parametrize("codigo_http", [401, 500, 503])
def test_un_error_de_la_api_es_503_sin_reintentos(client, supabase_falso, codigo_http):
    supabase_falso.responder = lambda p: httpx.Response(
        codigo_http, json={"code": "XX000", "message": "fallo"}
    )

    salida = client.get("/salud/datos")

    assert (salida.status_code, salida.get_json()) == (503, {"estado": "error"})
    assert len(supabase_falso.peticiones) == 1


@pytest.mark.parametrize("clase, origen", FALLOS)
def test_un_fallo_de_red_es_503_y_registra_solo_el_tipo(
    client, supabase_falso, caplog, clase, origen
):
    supabase_falso.responder = fallo_de_red(clase, origen)

    with caplog.at_level(logging.DEBUG):
        salida = client.get("/salud/datos")

    assert (salida.status_code, salida.get_json()) == (503, {"estado": "error"})
    assert len(supabase_falso.peticiones) == 1
    assert origen.__name__ in caplog.text
    assert not any(secreto in caplog.text for secreto in SECRETOS)


def entrar(client):
    return client.post("/login", data={"email": "ana@example.com", "password": "x"})


def abrir_sesion(client, expira_en):
    with client.session_transaction() as sesion:
        sesion.update(access_token="a", refresh_token="r", expira_en=expira_en)


@pytest.mark.parametrize("clase, origen", FALLOS)
@pytest.mark.parametrize("operacion", ["busqueda", "login", "renovacion", "logout"])
def test_los_demas_fallos_registran_el_tipo_original(
    client, supabase_falso, caplog, operacion, clase, origen
):
    supabase_falso.responder = fallo_de_red(clase, origen)
    if operacion != "login":
        abrir_sesion(client, 0 if operacion == "renovacion" else 4_000_000_000)

    with caplog.at_level(logging.DEBUG):
        if operacion == "login":
            entrar(client)
        elif operacion == "logout":
            client.post("/logout")
        else:
            client.get("/", query_string={"q": "Lucía"})

    assert supabase_falso.peticiones
    assert origen.__name__ in caplog.text
    assert not any(secreto in caplog.text for secreto in SECRETOS)
