"""Límite de intentos fallidos de inicio de sesión."""

import logging

import httpx
import pytest
from supabase_auth.errors import AuthApiError, AuthRetryableError, AuthUnknownError

from crm.config import cargar_config
from fake_supabase import CLAVE, error_api

BLOQUEO = "Demasiados intentos. Espera 15 minutos"
INCORRECTOS = "Correo o contraseña incorrectos."


@pytest.fixture(autouse=True)
def fuera_de_vercel(monkeypatch):
    monkeypatch.delenv("VERCEL", raising=False)


def entrar(client, email="ana@example.com", clave=CLAVE, ip="203.0.113.7", **otros):
    return client.post(
        "/login",
        data={"email": email, "password": clave},
        environ_overrides={"REMOTE_ADDR": ip},
        **otros,
    )


def fallar(client, veces=5, **otros):
    return [entrar(client, clave="mala", **otros) for _ in range(veces)]


def test_al_sexto_intento_bloquea_sin_llamar_a_auth(client, supabase):
    assert [r.status_code for r in fallar(client)] == [200] * 5

    respuesta = entrar(client)  # con la contraseña buena

    assert respuesta.status_code == 429
    assert BLOQUEO in respuesta.text
    assert supabase.llamadas_login == 5


def test_los_intentos_bloqueados_no_alargan_el_bloqueo(client, supabase):
    fallar(client)
    supabase.avanzar(14 * 60)
    assert entrar(client).status_code == 429

    supabase.avanzar(61)

    assert entrar(client).status_code == 302


def test_entrar_bien_pone_la_cuenta_a_cero(client, supabase):
    fallar(client, 4)
    assert entrar(client).status_code == 302
    client.post("/logout")

    assert [r.status_code for r in fallar(client)] == [200] * 5


@pytest.mark.parametrize(
    "otro",
    [{"email": "ajeno@example.com"}, {"ip": "203.0.113.8"}],
    ids=["otro correo", "otra ip"],
)
def test_la_cuenta_es_por_ip_y_correo(client, otro):
    fallar(client)

    assert entrar(client, **{"clave": "mala", **otro}).status_code == 200


def test_las_mayusculas_del_correo_no_dan_mas_intentos(client):
    fallar(client)

    assert entrar(client, email="ANA@Example.com").status_code == 429


@pytest.mark.parametrize(
    "primera, segunda, codigo",
    [
        ("2001:db8:1:2::1", "2001:db8:1:2:ffff::9", 429),  # mismo /64
        ("2001:db8:1:2::1", "2001:db8:1:3::1", 302),
        ("::ffff:203.0.113.7", "203.0.113.7", 429),  # IPv4 dentro de IPv6
        ("::ffff:203.0.113.7", "::ffff:203.0.113.8", 302),
    ],
)
def test_ipv6_se_cuenta_por_bloque_64(client, primera, segunda, codigo):
    fallar(client, ip=primera)

    assert entrar(client, ip=segunda).status_code == codigo


def test_en_docker_sin_proxy_no_se_fia_de_cabeceras(client):
    for numero in range(5):
        fallar(
            client,
            1,
            headers={
                "X-Forwarded-For": f"198.51.100.{numero}",
                "X-Real-IP": f"198.51.100.{numero}",
            },
        )

    assert entrar(client).status_code == 429


def test_detras_de_caddy_vale_el_ultimo_x_forwarded_for(app, client):
    app.config["PROXY_DE_CONFIANZA"] = True
    for numero in range(5):
        fallar(
            client,
            1,
            ip="172.18.0.1",
            headers={
                "X-Forwarded-For": f"198.51.100.{numero}, 203.0.113.50",
                "X-Real-IP": f"198.51.100.{numero}",
            },
        )

    misma = {"X-Forwarded-For": "203.0.113.50"}
    otra = {"X-Forwarded-For": "203.0.113.51"}
    assert entrar(client, ip="172.18.0.1", headers=misma).status_code == 429
    assert entrar(client, ip="172.18.0.1", headers=otra).status_code == 302


def test_en_vercel_vale_x_real_ip(client, monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    for numero in range(5):
        fallar(
            client,
            1,
            ip=f"10.0.0.{numero}",
            headers={
                "X-Real-IP": "203.0.113.50",
                "X-Forwarded-For": f"198.51.100.{numero}",
            },
        )

    misma = {"X-Real-IP": "203.0.113.50"}
    otra = {"X-Real-IP": "203.0.113.51"}
    assert entrar(client, headers=misma).status_code == 429
    assert entrar(client, headers=otra).status_code == 302


def test_no_se_guardan_ni_la_ip_ni_el_correo(client, supabase):
    fallar(client, 1)

    (clave,) = supabase.intentos
    assert len(clave) == 64
    assert set(clave) <= set("0123456789abcdef")


def test_la_clave_depende_del_secreto(app, client, supabase):
    fallar(client, 1)
    app.config["SECRET_KEY"] = "otra-otra-otra-otra-otra-otra-otra-otra"
    fallar(client, 1)

    assert len(supabase.intentos) == 2


@pytest.mark.parametrize(
    "fallo", [httpx.ConnectError("sin red"), error_api("PGRST202")]
)
def test_si_el_contador_falla_se_entra_y_queda_aviso(client, supabase, caplog, fallo):
    supabase.fallo_contador = fallo

    with caplog.at_level(logging.WARNING):
        respuesta = entrar(client)

    assert respuesta.status_code == 302
    assert "contador de intentos" in caplog.text
    assert "ana@example.com" not in caplog.text
    assert "203.0.113.7" not in caplog.text


@pytest.mark.parametrize(
    "fallo",
    [
        httpx.ConnectError("sin red"),
        AuthRetryableError("caído", 503),
        AuthApiError("rate", 429, "over_request_rate_limit"),
        AuthApiError("error interno", 500, "unexpected_failure"),
        AuthUnknownError("respuesta ilegible", ValueError()),
    ],
    ids=["red", "503", "429", "500", "ilegible"],
)
def test_una_caida_de_supabase_auth_no_cuenta(client, supabase, fallo):
    supabase.fallo = fallo
    for _ in range(6):
        entrar(client)
    supabase.fallo = None

    assert entrar(client).status_code == 302


def test_cuenta_no_autorizada_no_confirma_la_contrasena(client, supabase):
    mala = entrar(client, "ajeno@example.com", "mala")
    buena = entrar(client, "ajeno@example.com")

    assert INCORRECTOS in mala.text
    assert INCORRECTOS in buena.text
    assert "autorizada" not in buena.text
    assert len(supabase.revocados) == 1


def test_cuenta_no_autorizada_tambien_se_bloquea(client):
    for _ in range(5):
        entrar(client, "ajeno@example.com")

    assert entrar(client, "ajeno@example.com").status_code == 429


@pytest.mark.parametrize(
    "valor, esperado", [(None, False), ("false", False), ("true", True)]
)
def test_configuracion_del_proxy(valor, esperado):
    entorno = {
        "SUPABASE_URL": "https://ejemplo.supabase.co",
        "SUPABASE_KEY": "sb_publishable_prueba",
        "FLASK_SECRET_KEY": "prueba-prueba-prueba-prueba-prueba",
    }
    if valor is not None:
        entorno["PROXY_DE_CONFIANZA"] = valor

    assert cargar_config(entorno)["PROXY_DE_CONFIANZA"] is esperado
