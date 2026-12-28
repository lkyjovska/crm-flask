import re
import time

import httpx
import pytest
from supabase_auth.errors import AuthApiError, AuthRetryableError, AuthUnknownError

from fake_supabase import CLAVE

PIE = "Proyecto educativo · Clínica ficticia"


def entrar(client, email="ana@example.com", clave=CLAVE, url="/login"):
    return client.post(url, data={"email": email, "password": clave})


def sesion_de(client):
    with client.session_transaction() as sesion:
        return dict(sesion)


def caducar(client, segundos=-10):
    with client.session_transaction() as sesion:
        sesion["expira_en"] = int(time.time()) + segundos


def test_login_correcto(client):
    respuesta = entrar(client)

    assert respuesta.status_code == 302
    assert respuesta.location == "/"
    assert sesion_de(client)["email"] == "ana@example.com"
    pagina = client.get("/")
    assert pagina.status_code == 200
    assert "Salir" in pagina.text


def test_cookie_de_sesion_protegida(client):
    cookie = entrar(client).headers["Set-Cookie"]

    assert "Secure" in cookie
    assert "HttpOnly" in cookie
    assert "SameSite=Lax" in cookie
    assert len(cookie) < 4093


@pytest.mark.parametrize(
    "email, clave",
    [("ana@example.com", "mala"), ("nadie@example.com", CLAVE)],
)
def test_login_incorrecto(client, email, clave):
    respuesta = entrar(client, email, clave)

    assert "Correo o contraseña incorrectos" in respuesta.text
    assert "access_token" not in sesion_de(client)


def test_cuenta_no_autorizada(client, supabase):
    respuesta = entrar(client, "ajeno@example.com")

    assert "Correo o contraseña incorrectos." in respuesta.text
    assert "access_token" not in sesion_de(client)
    assert len(supabase.revocados) == 1


@pytest.mark.parametrize(
    "fallo, mensaje",
    [
        (AuthRetryableError("caído", 503), "No se pudo conectar"),
        (httpx.ConnectError("sin red"), "No se pudo conectar"),
        (AuthApiError("rate", 429, "over_request_rate_limit"), "Demasiados intentos"),
    ],
)
def test_fallos_del_servicio(client, supabase, fallo, mensaje):
    supabase.fallo = fallo

    assert mensaje in entrar(client).text


def test_validacion_no_llama_a_supabase(client, supabase):
    respuesta = entrar(client, "no-es-un-correo", "")

    assert "El correo no es válido" in respuesta.text
    assert "Escribe tu contraseña" in respuesta.text
    assert supabase.clientes_creados == []


def test_todas_las_rutas_privadas_exigen_sesion(app, client):
    publicas = {"estaticos", "salud", "salud_datos", "auth.login", "auth.logout"}
    for regla in app.url_map.iter_rules():
        if regla.endpoint in publicas:
            continue
        ruta = re.sub(r"<int:[^>]+>", "1", regla.rule)
        ruta = re.sub(r"<[^>]+>", "00000000-0000-4000-8000-000000000000", ruta)
        for metodo in regla.methods & {"GET", "POST"}:
            respuesta = client.open(ruta, method=metodo)
            assert respuesta.status_code == 302, (metodo, ruta)
            assert respuesta.location.startswith("/login"), (metodo, ruta)


@pytest.mark.parametrize(
    "destino",
    [
        "https://malo.example",
        "//malo.example",
        "////malo.example",
        "/\\malo.example",
        "/\t/malo.example",
    ],
)
def test_no_redirige_fuera_del_sitio(client, destino):
    respuesta = client.post(
        "/login",
        query_string={"next": destino},
        data={"email": "ana@example.com", "password": CLAVE},
    )

    assert respuesta.location == "/"


def test_redirige_a_la_ruta_interna_pedida(client):
    respuesta = entrar(client, url="/login?next=/clientes/nuevo")

    assert respuesta.location == "/clientes/nuevo"


def test_logout(logueado, supabase):
    token = sesion_de(logueado)["access_token"]

    respuesta = logueado.post("/logout")

    assert respuesta.location == "/login"
    assert supabase.revocados == [token]
    assert "access_token" not in sesion_de(logueado)


def test_salir_con_el_token_caducado_anula_uno_renovado(logueado, supabase):
    caducado = sesion_de(logueado)["access_token"]
    caducar(logueado)

    logueado.post("/logout")

    (anulado,) = supabase.revocados
    assert anulado != caducado
    assert "access_token" not in sesion_de(logueado)


@pytest.mark.parametrize(
    "fallo",
    [
        AuthApiError("rate", 429, "over_request_rate_limit"),
        AuthRetryableError("caído", 503),
        httpx.ConnectError("sin red"),
    ],
)
def test_salir_sin_poder_renovar_lo_intenta_igualmente(logueado, supabase, fallo):
    caducado = sesion_de(logueado)["access_token"]
    caducar(logueado)
    supabase.fallo = fallo

    respuesta = logueado.post("/logout")

    assert respuesta.location == "/login"
    assert supabase.revocados == [caducado]
    assert "access_token" not in sesion_de(logueado)


def test_logout_solo_por_post(logueado):
    assert logueado.get("/logout").status_code == 405


def test_renueva_el_token_caducado(logueado, supabase):
    anterior = sesion_de(logueado)["access_token"]
    caducar(logueado)

    assert logueado.get("/").status_code == 200
    assert sesion_de(logueado)["access_token"] != anterior


def test_si_no_puede_renovar_cierra_la_sesion(logueado, supabase):
    caducar(logueado)
    supabase.refrescos.clear()

    respuesta = logueado.get("/")

    assert respuesta.location == "/login"
    assert "access_token" not in sesion_de(logueado)


def test_un_corte_al_renovar_no_cierra_la_sesion(logueado, supabase):
    caducar(logueado)
    supabase.fallo = AuthRetryableError("caído", 503)

    assert logueado.get("/").status_code == 503
    assert "access_token" in sesion_de(logueado)


@pytest.mark.parametrize(
    "fallo",
    [
        AuthApiError("rate", 429, "over_request_rate_limit"),
        AuthApiError("error interno", 500, "unexpected_failure"),
        AuthUnknownError("respuesta ilegible", ValueError()),
    ],
    ids=["429", "500", "ilegible"],
)
def test_un_fallo_pasajero_al_renovar_no_expulsa(logueado, supabase, fallo):
    antes = sesion_de(logueado)
    caducar(logueado)
    supabase.fallo = fallo

    respuesta = logueado.get("/")

    assert respuesta.status_code == 503
    assert "El servicio está ocupado" in respuesta.text
    assert sesion_de(logueado)["refresh_token"] == antes["refresh_token"]


def test_un_cliente_distinto_por_peticion(logueado, supabase):
    supabase.clientes_creados.clear()

    logueado.post("/logout")
    entrar(logueado)

    assert len({id(c) for c in supabase.clientes_creados}) == len(
        supabase.clientes_creados
    )


def test_post_sin_csrf_rechazado(app, client):
    app.config["WTF_CSRF_ENABLED"] = True

    respuesta = entrar(client)

    assert respuesta.location == "/login"  # rechazado, con aviso
    assert "access_token" not in sesion_de(client)


@pytest.mark.parametrize("ruta, codigo", [("/login", 200), ("/no-existe", 404)])
def test_pie_de_pagina_sin_sesion(client, ruta, codigo):
    respuesta = client.get(ruta)

    assert respuesta.status_code == codigo
    assert PIE in respuesta.text
    assert respuesta.headers["Cache-Control"] == "no-store"


def test_pie_de_pagina_con_sesion(logueado):
    assert PIE in logueado.get("/").text
