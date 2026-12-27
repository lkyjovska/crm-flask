import pytest

from fake_supabase import error_api

INEXISTENTE = "/clientes/00000000-0000-4000-8000-000000000000"


@pytest.fixture
def cliente(supabase):
    return supabase.crear_fila_cliente(nombre="Lucía Ferrer")


def ruta(cliente):
    return f"/clientes/{cliente['id']}"


def notas(supabase):
    return supabase.tablas["notas"]


def test_ficha_sin_notas(logueado, cliente):
    pagina = logueado.get(ruta(cliente))

    assert pagina.status_code == 200
    assert "Lucía Ferrer" in pagina.text
    assert "01/01/2026" in pagina.text
    assert "no tiene notas" in pagina.text
    assert "Proyecto educativo · Clínica ficticia" in pagina.text


def test_la_lista_enlaza_con_la_ficha(logueado, cliente):
    assert f'href="{ruta(cliente)}"' in logueado.get("/").text


def test_anadir_nota(logueado, supabase, cliente):
    respuesta = logueado.post(ruta(cliente), data={"texto": "  Vacuna\r\nanual  "})

    assert respuesta.location == ruta(cliente)
    (nota,) = notas(supabase)
    assert nota["texto"] == "Vacuna\nanual"
    assert nota["cliente_id"] == cliente["id"]
    assert "Vacuna\nanual" in logueado.get(ruta(cliente)).text


def test_solo_se_ven_las_notas_del_cliente(logueado, supabase, cliente):
    otro = supabase.crear_fila_cliente(nombre="Otro")
    logueado.post(ruta(otro), data={"texto": "Nota ajena"})

    assert "Nota ajena" not in logueado.get(ruta(cliente)).text


@pytest.mark.parametrize(
    "texto, mensaje",
    [
        ("   ", "Escribe el texto de la nota."),
        ("a" * 2001, "Máximo 2000 caracteres."),
    ],
)
def test_validacion(logueado, supabase, cliente, texto, mensaje):
    respuesta = logueado.post(ruta(cliente), data={"texto": texto})

    assert mensaje in respuesta.text
    assert notas(supabase) == []


def test_el_html_de_una_nota_se_escapa(logueado, cliente):
    logueado.post(ruta(cliente), data={"texto": "<script>alert(1)</script>"})

    assert "<script>alert" not in logueado.get(ruta(cliente)).text


@pytest.mark.parametrize("metodo", ["GET", "POST"])
def test_cliente_inexistente(logueado, supabase, metodo):
    respuesta = logueado.open(INEXISTENTE, method=metodo, data={"texto": "x"})

    assert respuesta.status_code == 404
    assert notas(supabase) == []


def test_cliente_borrado_al_guardar_la_nota(logueado, supabase, cliente, monkeypatch):
    def borrado(self):
        raise error_api("23503")

    monkeypatch.setattr("fake_supabase.FakeQuery._insertar", borrado)

    assert logueado.post(ruta(cliente), data={"texto": "x"}).status_code == 404


def test_la_baja_borra_las_notas(logueado, supabase, cliente):
    logueado.post(ruta(cliente), data={"texto": "Se borra"})

    logueado.post(f"{ruta(cliente)}/baja")

    assert notas(supabase) == []


def test_sin_csrf_rechazada(app, logueado, supabase, cliente):
    app.config["WTF_CSRF_ENABLED"] = True

    assert logueado.post(ruta(cliente), data={"texto": "x"}).status_code == 400
    assert notas(supabase) == []
