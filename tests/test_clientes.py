import pytest


@pytest.fixture
def datos(supabase):
    supabase.crear_fila_cliente(
        nombre="Lucía Ferrer", email="lucia@example.com", estado="activo"
    )
    supabase.crear_fila_cliente(
        nombre="Marcos Ibáñez", telefono="600 000 002", empresa="Granja Los Olivos"
    )
    supabase.crear_fila_cliente(nombre='Rara (50%) "a_b", c*d \\ e')


def nombres(respuesta):
    return [
        n for n in ("Lucía Ferrer", "Marcos Ibáñez", "Rara (50%)")
        if n in respuesta.text
    ]


def test_listado(logueado, datos):
    assert len(nombres(logueado.get("/"))) == 3


def test_listado_vacio(logueado):
    assert "No hay clientes que mostrar" in logueado.get("/").text


@pytest.mark.parametrize(
    "texto, esperado",
    [
        ("lucía", ["Lucía Ferrer"]),
        ("lucia@", ["Lucía Ferrer"]),
        ("000 002", ["Marcos Ibáñez"]),
        ("olivos", ["Marcos Ibáñez"]),
        ("(50%)", ["Rara (50%)"]),
        ('"a_b",', ["Rara (50%)"]),
        ("c*d", ["Rara (50%)"]),
        ("\\ e", ["Rara (50%)"]),
        ("%", ["Rara (50%)"]),
        ("_", ["Rara (50%)"]),
        ("nadie", []),
        ('x",estado.eq.activo', []),
    ],
)
def test_busqueda(logueado, datos, texto, esperado):
    respuesta = logueado.get("/", query_string={"q": texto})

    assert respuesta.status_code == 200
    assert nombres(respuesta) == esperado


def test_filtro_por_estado(logueado, datos):
    assert nombres(logueado.get("/?estado=activo")) == ["Lucía Ferrer"]


def test_estado_desconocido_se_ignora(logueado, datos):
    assert len(nombres(logueado.get("/?estado=otro"))) == 3


def test_paginacion(logueado, supabase):
    for _ in range(21):
        supabase.crear_fila_cliente()

    primera = logueado.get("/")
    segunda = logueado.get("/?pagina=2")

    assert primera.text.count("<td>Cliente") == 20
    assert "Siguiente" in primera.text
    assert segunda.text.count("<td>Cliente") == 1
    assert "Anterior" in segunda.text
    assert "Siguiente" not in segunda.text


@pytest.mark.parametrize("pagina", ["0", "-3", "abc", "999999999999"])
def test_pagina_no_valida(logueado, datos, pagina):
    assert logueado.get(f"/?pagina={pagina}").status_code == 200


def test_el_html_de_los_datos_se_escapa(logueado, supabase):
    supabase.crear_fila_cliente(nombre="<script>alert(1)</script>")

    respuesta = logueado.get("/")

    assert "<script>alert" not in respuesta.text
    assert "&lt;script&gt;" in respuesta.text


def test_sesion_rechazada_por_la_base_de_datos(logueado, supabase):
    supabase.tokens.clear()

    respuesta = logueado.get("/")

    assert respuesta.location == "/login"
    with logueado.session_transaction() as sesion:
        assert "access_token" not in sesion
