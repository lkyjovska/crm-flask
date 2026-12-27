import pytest

NADIE = "00000000-0000-4000-8000-000000000000"


@pytest.fixture
def cliente(supabase):
    return supabase.crear_fila_cliente(nombre="Lucía Ferrer")


def ficha(cliente):
    return f"/clientes/{cliente['id']}"


def mascotas(supabase):
    return supabase.tablas["mascotas"]


FORMULARIO = {"nombre": "  Misu ", "especie": "gato", "raza": ""}


def test_el_apartado_va_encima_de_las_notas(logueado, supabase, cliente):
    supabase.crear_fila_mascota(cliente["id"], nombre="Nala", raza="Labrador")

    pagina = logueado.get(ficha(cliente)).text

    assert "Nala" in pagina and "perro · Labrador" in pagina
    assert pagina.index("<h2>Mascotas</h2>") < pagina.index("<h2>Notas</h2>")


def test_sin_mascotas(logueado, cliente):
    assert "no tiene mascotas" in logueado.get(ficha(cliente)).text


def test_la_lista_muestra_sus_nombres(logueado, supabase, cliente):
    supabase.crear_fila_mascota(cliente["id"], nombre="Nala")
    supabase.crear_fila_mascota(cliente["id"], nombre="Misu")

    pagina = logueado.get("/").text

    assert '<td data-etiqueta="Mascotas"><span class="valor">Misu, Nala</span>' in pagina


@pytest.mark.parametrize("texto", ["nala", "Mis", "ferrer"])
def test_buscar_por_mascota_o_por_cliente(logueado, supabase, cliente, texto):
    otro = supabase.crear_fila_cliente(nombre="Marcos")
    supabase.crear_fila_mascota(cliente["id"], nombre="Nala")
    supabase.crear_fila_mascota(cliente["id"], nombre="Misu")
    supabase.crear_fila_mascota(otro["id"], nombre="Trufa")

    pagina = logueado.get("/", query_string={"q": texto}).text

    assert "Lucía Ferrer" in pagina
    assert "Marcos" not in pagina


def test_solo_las_del_cliente(logueado, supabase, cliente):
    otro = supabase.crear_fila_cliente(nombre="Otro")
    supabase.crear_fila_mascota(otro["id"], nombre="Ajena")

    assert "Ajena" not in logueado.get(ficha(cliente)).text


def test_alta(logueado, supabase, cliente):
    ruta = f"{ficha(cliente)}/mascotas/nueva"
    assert logueado.get(ruta).status_code == 200

    respuesta = logueado.post(ruta, data=FORMULARIO)

    assert respuesta.location == ficha(cliente)
    (mascota,) = mascotas(supabase)
    assert (mascota["nombre"], mascota["especie"], mascota["raza"]) == (
        "Misu", "gato", None,
    )


@pytest.mark.parametrize(
    "cambios, mensaje",
    [
        ({"nombre": "  "}, "El nombre es obligatorio."),
        ({"nombre": "a" * 61}, "Máximo 60 caracteres."),
        ({"raza": "a" * 61}, "Máximo 60 caracteres."),
        ({"especie": "dragón"}, "Not a valid choice"),
    ],
)
def test_validacion(logueado, supabase, cliente, cambios, mensaje):
    respuesta = logueado.post(
        f"{ficha(cliente)}/mascotas/nueva", data={**FORMULARIO, **cambios}
    )

    assert mensaje in respuesta.text
    assert mascotas(supabase) == []


def test_edicion(logueado, supabase, cliente):
    mascota = supabase.crear_fila_mascota(cliente["id"], raza="Labrador")
    ruta = f"{ficha(cliente)}/mascotas/{mascota['id']}/editar"

    assert 'value="Labrador"' in logueado.get(ruta).text
    respuesta = logueado.post(ruta, data=FORMULARIO)

    assert respuesta.location == ficha(cliente)
    assert (mascota["nombre"], mascota["especie"], mascota["raza"]) == (
        "Misu", "gato", None,
    )


def test_quitar_pide_confirmacion(logueado, supabase, cliente):
    mascota = supabase.crear_fila_mascota(cliente["id"])
    ruta = f"{ficha(cliente)}/mascotas/{mascota['id']}/quitar"

    assert "Quitar a Nala" in logueado.get(ruta).text
    assert mascotas(supabase) == [mascota]

    assert logueado.post(ruta).location == ficha(cliente)
    assert mascotas(supabase) == []
    assert supabase.tablas["clientes"] == [cliente]


@pytest.mark.parametrize("accion", ["editar", "quitar"])
@pytest.mark.parametrize("metodo", ["GET", "POST"])
def test_no_se_toca_la_mascota_de_otro_cliente(
    logueado, supabase, cliente, accion, metodo
):
    otro = supabase.crear_fila_cliente(nombre="Otro")
    ajena = supabase.crear_fila_mascota(otro["id"], nombre="Ajena")

    respuesta = logueado.open(
        f"{ficha(cliente)}/mascotas/{ajena['id']}/{accion}",
        method=metodo,
        data=FORMULARIO,
    )

    assert respuesta.status_code == 404
    assert mascotas(supabase) == [ajena]
    assert ajena["nombre"] == "Ajena"


def test_cliente_inexistente(logueado, supabase):
    respuesta = logueado.post(f"/clientes/{NADIE}/mascotas/nueva", data=FORMULARIO)

    assert respuesta.status_code == 404
    assert mascotas(supabase) == []


def test_la_baja_del_cliente_borra_sus_mascotas(logueado, supabase, cliente):
    supabase.crear_fila_mascota(cliente["id"])

    logueado.post(f"{ficha(cliente)}/baja")

    assert mascotas(supabase) == []


@pytest.mark.parametrize("accion", ["nueva", "1/quitar"])
def test_sin_csrf_rechazada(app, logueado, supabase, cliente, accion):
    supabase.crear_fila_mascota(cliente["id"])
    app.config["WTF_CSRF_ENABLED"] = True

    respuesta = logueado.post(f"{ficha(cliente)}/mascotas/{accion}", data=FORMULARIO)

    assert respuesta.status_code == 400
    assert len(mascotas(supabase)) == 1
