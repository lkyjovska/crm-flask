import pytest

from crm.config import ErrorConfiguracion, cargar_config

ENTORNO = {
    "SUPABASE_URL": "https://ejemplo.supabase.co",
    "SUPABASE_KEY": "sb_publishable_prueba",
    "FLASK_SECRET_KEY": "prueba-prueba-prueba-prueba-prueba",
}


def test_configuracion_completa():
    config = cargar_config(ENTORNO)

    assert config["SECRET_KEY"] == ENTORNO["FLASK_SECRET_KEY"]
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


def test_rechaza_una_clave_secreta_corta_sin_mostrarla():
    corta = "NoDebeVerse" + "x" * 20  # 31 caracteres

    with pytest.raises(ErrorConfiguracion, match="FLASK_SECRET_KEY") as error:
        cargar_config({**ENTORNO, "FLASK_SECRET_KEY": corta})

    assert "NoDebeVerse" not in str(error.value)


def test_acepta_una_clave_secreta_de_32_caracteres():
    config = cargar_config({**ENTORNO, "FLASK_SECRET_KEY": "x" * 32})

    assert config["SECRET_KEY"] == "x" * 32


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
