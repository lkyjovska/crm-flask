import pytest

from crm.config import ErrorConfiguracion, cargar_config

ENTORNO = {
    "SUPABASE_URL": "https://ejemplo.supabase.co",
    "SUPABASE_KEY": "sb_publishable_prueba",
    "FLASK_SECRET_KEY": "clave-de-prueba",
}


def test_configuracion_completa():
    config = cargar_config(ENTORNO)

    assert config["SECRET_KEY"] == "clave-de-prueba"
    assert config["SESSION_COOKIE_SECURE"] is True
    assert config["SESSION_COOKIE_HTTPONLY"] is True
    assert config["SESSION_COOKIE_SAMESITE"] == "Lax"


@pytest.mark.parametrize("nombre", sorted(ENTORNO))
@pytest.mark.parametrize("valor", [None, "", "   "])
def test_falla_si_falta_una_variable(nombre, valor):
    entorno = dict(ENTORNO)
    if valor is None:
        del entorno[nombre]
    else:
        entorno[nombre] = valor

    with pytest.raises(ErrorConfiguracion, match=nombre):
        cargar_config(entorno)


def test_rechaza_clave_no_publishable_sin_mostrarla():
    entorno = {**ENTORNO, "SUPABASE_KEY": "sb_secret_no_debe_verse"}

    with pytest.raises(ErrorConfiguracion) as error:
        cargar_config(entorno)

    assert "no_debe_verse" not in str(error.value)


@pytest.mark.parametrize(
    "valor, esperado",
    [("false", False), ("FALSE", False), ("0", False), ("no", False),
     ("true", True), ("", True), ("cualquiera", True)],
)
def test_cookie_secure(valor, esperado):
    config = cargar_config({**ENTORNO, "COOKIE_SECURE": valor})

    assert config["SESSION_COOKIE_SECURE"] is esperado
