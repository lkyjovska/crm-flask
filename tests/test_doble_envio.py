"""El formulario de entrada enviado dos veces (visto en un móvil real).

El primer envío inicia la sesión y descarta el token CSRF anterior; el segundo
llega con ese token viejo.
"""

import re

AVISO = "El formulario había caducado. Vuelve a intentarlo."


def token_del_formulario(client):
    pagina = client.get("/login").text
    return re.search(r'name="csrf_token" type="hidden" value="([^"]+)"', pagina)[1]


def segundo_envio(client, token):
    return client.post("/login", data={"csrf_token": token})


def test_con_la_sesion_ya_iniciada_va_a_la_lista(app, client, request):
    app.config["WTF_CSRF_ENABLED"] = True
    token_viejo = token_del_formulario(client)
    app.config["WTF_CSRF_ENABLED"] = False
    request.getfixturevalue("logueado")  # el primer envío, que sí entra
    app.config["WTF_CSRF_ENABLED"] = True

    respuesta = segundo_envio(client, token_viejo)

    assert respuesta.status_code == 302
    assert respuesta.location == "/"
    assert client.get("/").status_code == 200


def test_sin_sesion_vuelve_al_login_con_un_aviso(app, client):
    app.config["WTF_CSRF_ENABLED"] = True

    respuesta = segundo_envio(client, "token-viejo")

    assert respuesta.status_code == 302
    assert respuesta.location == "/login"
    assert AVISO in client.get("/login").text
    with client.session_transaction() as sesion:
        assert "access_token" not in sesion


def test_doble_toque_en_salir(app, logueado):
    app.config["WTF_CSRF_ENABLED"] = True
    pagina = logueado.get("/").text
    token = re.search(r'name="csrf_token" value="([^"]+)"', pagina)[1]
    primero = logueado.post("/logout", data={"csrf_token": token})

    segundo = logueado.post("/logout", data={"csrf_token": token})

    assert primero.location == segundo.location == "/login"
    entrada = logueado.get("/login").text
    assert entrada.count("Has cerrado la sesión.") == 1


def test_salir_con_un_token_falso_no_cierra_la_sesion(app, logueado):
    app.config["WTF_CSRF_ENABLED"] = True

    respuesta = logueado.post("/logout", data={"csrf_token": "token-falso"})

    assert respuesta.status_code == 400
    with logueado.session_transaction() as sesion:
        assert "access_token" in sesion


def test_los_demas_formularios_siguen_rechazando_con_400(app, logueado):
    app.config["WTF_CSRF_ENABLED"] = True

    respuesta = logueado.post("/clientes/nuevo", data={"csrf_token": "token-viejo"})

    assert respuesta.status_code == 400
