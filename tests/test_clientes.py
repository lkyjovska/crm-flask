import re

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


def cifras(respuesta):
    return dict(re.findall(r"<dt>(\w+)</dt>\s*<dd>(\d+)</dd>", respuesta.text))


def test_panel_de_cifras(logueado, supabase, datos):
    cliente = supabase.tablas["clientes"][0]
    logueado.post(f"/clientes/{cliente['id']}", data={"texto": "Una"})
    logueado.post(f"/clientes/{cliente['id']}", data={"texto": "Dos"})
    supabase.crear_fila_mascota(cliente["id"])
    esperado = {
        "Clientes": "3", "Activos": "1", "Leads": "2", "Mascotas": "1", "Notas": "2",
    }

    assert cifras(logueado.get("/")) == esperado
    # La búsqueda filtra la lista, no el resumen.
    filtrada = logueado.post("/", data={"q": "olivos", "estado": "activo"})
    assert cifras(filtrada) == esperado


def test_panel_sin_datos(logueado):
    assert set(cifras(logueado.get("/")).values()) == {"0"}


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
    respuesta = logueado.post("/", data={"q": texto})

    assert respuesta.status_code == 200
    assert nombres(respuesta) == esperado


def test_el_correo_solo_se_parte_por_la_arroba(logueado, supabase):
    cliente = supabase.crear_fila_cliente(email="nombre.largo@example.com")

    for ruta in ("/", f"/clientes/{cliente['id']}"):
        assert "nombre.largo<wbr>@example.com" in logueado.get(ruta).text


def test_filtro_por_estado(logueado, datos):
    respuesta = logueado.post("/", data={"estado": "activo"})

    assert nombres(respuesta) == ["Lucía Ferrer"]


def test_estado_desconocido_se_ignora(logueado, datos):
    assert len(nombres(logueado.post("/", data={"estado": "otro"}))) == 3


def test_paginacion(logueado, supabase):
    for _ in range(21):
        supabase.crear_fila_cliente()

    primera = logueado.get("/")
    segunda = logueado.post("/", data={"pagina": "2"})

    assert primera.text.count(">Cliente 0") == 20
    assert "Siguiente" in primera.text
    assert segunda.text.count(">Cliente 0") == 1
    assert "Anterior" in segunda.text
    assert "Siguiente" not in segunda.text


@pytest.mark.parametrize("pagina", ["0", "-3", "abc", "999999999999"])
def test_pagina_no_valida(logueado, datos, pagina):
    assert logueado.post("/", data={"pagina": pagina}).status_code == 200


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


FORMULARIO = {
    "nombre": "  Nerea Salas  ",
    "email": " Nerea@Example.com ",
    "telefono": "",
    "empresa": "",
    "estado": "lead",
}


def guardados(supabase):
    return supabase.tablas["clientes"]


def test_alta(logueado, supabase):
    respuesta = logueado.post("/clientes/nuevo", data=FORMULARIO)

    assert respuesta.location == "/"
    (cliente,) = guardados(supabase)
    assert cliente["nombre"] == "Nerea Salas"
    assert cliente["email"] == "nerea@example.com"
    assert cliente["telefono"] is None
    assert cliente["empresa"] is None
    assert "Cliente creado" in logueado.get("/").text


def test_varios_clientes_sin_correo(logueado, supabase):
    for _ in range(2):
        logueado.post("/clientes/nuevo", data={**FORMULARIO, "email": "  "})

    assert [c["email"] for c in guardados(supabase)] == [None, None]


def test_correo_repetido_en_el_alta(logueado, supabase):
    supabase.crear_fila_cliente(email="nerea@example.com")

    respuesta = logueado.post("/clientes/nuevo", data=FORMULARIO)

    assert respuesta.status_code == 200
    assert "Ya existe un cliente con ese correo." in respuesta.text
    assert len(guardados(supabase)) == 1


@pytest.mark.parametrize(
    "cambios, mensaje",
    [
        ({"nombre": "   "}, "El nombre es obligatorio."),
        ({"nombre": "a" * 101}, "Máximo 100 caracteres."),
        ({"email": "no-vale"}, "El correo no es válido."),
        ({"telefono": "1" * 31}, "Máximo 30 caracteres."),
        ({"empresa": "a" * 101}, "Máximo 100 caracteres."),
        ({"estado": "otro"}, "Not a valid choice"),
    ],
)
def test_validacion_del_alta(logueado, supabase, cambios, mensaje):
    respuesta = logueado.post("/clientes/nuevo", data={**FORMULARIO, **cambios})

    assert respuesta.status_code == 200
    assert mensaje in respuesta.text
    assert guardados(supabase) == []


def test_edicion(logueado, supabase):
    cliente = supabase.crear_fila_cliente(nombre="Antes", telefono="600")
    ruta = f"/clientes/{cliente['id']}/editar"

    assert 'value="Antes"' in logueado.get(ruta).text
    respuesta = logueado.post(ruta, data={**FORMULARIO, "estado": "activo"})

    assert respuesta.location == "/"
    assert cliente["nombre"] == "Nerea Salas"
    assert cliente["estado"] == "activo"
    assert cliente["telefono"] is None


def test_editar_conservando_su_correo(logueado, supabase):
    cliente = supabase.crear_fila_cliente(email="nerea@example.com")

    respuesta = logueado.post(f"/clientes/{cliente['id']}/editar", data=FORMULARIO)

    assert respuesta.status_code == 302


def test_correo_repetido_en_la_edicion(logueado, supabase):
    supabase.crear_fila_cliente(email="nerea@example.com")
    otro = supabase.crear_fila_cliente(nombre="Otro")

    respuesta = logueado.post(f"/clientes/{otro['id']}/editar", data=FORMULARIO)

    assert "Ya existe un cliente con ese correo." in respuesta.text
    assert otro["nombre"] == "Otro"


def test_baja_pide_confirmacion(logueado, supabase):
    cliente = supabase.crear_fila_cliente(nombre="Se va")

    respuesta = logueado.get(f"/clientes/{cliente['id']}/baja")

    assert "Dar de baja a Se va" in respuesta.text
    assert "Proyecto educativo · Clínica ficticia" in respuesta.text
    assert guardados(supabase) == [cliente]


def test_la_baja_se_distingue_de_los_demas_botones(logueado, supabase):
    cliente = supabase.crear_fila_cliente()
    ficha = f"/clientes/{cliente['id']}"

    enlace = f'href="{ficha}/baja" class="peligro'
    assert f'{enlace} discreto"' in logueado.get("/").text  # en la lista
    assert f'{enlace}"' in logueado.get(ficha).text  # en la ficha, destacado
    confirmacion = logueado.get(f"{ficha}/baja").text
    assert confirmacion.count('class="peligro solido"') == 1


def test_baja(logueado, supabase):
    cliente = supabase.crear_fila_cliente()

    respuesta = logueado.post(f"/clientes/{cliente['id']}/baja")

    assert respuesta.location == "/"
    assert guardados(supabase) == []


@pytest.mark.parametrize("accion", ["editar", "baja"])
@pytest.mark.parametrize("metodo", ["GET", "POST"])
def test_cliente_inexistente(logueado, accion, metodo):
    ruta = f"/clientes/00000000-0000-4000-8000-000000000000/{accion}"

    respuesta = logueado.open(ruta, method=metodo, data=FORMULARIO)

    assert respuesta.status_code == 404


def test_baja_sin_csrf_rechazada(app, logueado, supabase):
    cliente = supabase.crear_fila_cliente()
    app.config["WTF_CSRF_ENABLED"] = True

    respuesta = logueado.post(f"/clientes/{cliente['id']}/baja")

    assert respuesta.status_code == 400
    assert guardados(supabase) == [cliente]


def test_pie_en_el_formulario(logueado):
    pagina = logueado.get("/clientes/nuevo")

    assert "Proyecto educativo · Clínica ficticia" in pagina.text
