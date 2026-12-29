import logging
from pathlib import Path

import pytest

NADIE = "00000000-0000-4000-8000-000000000000"
README = Path(__file__).parent.parent / "README.md"

CERRADOS = ("realizada", "cancelada", "no_vino")
ABIERTOS = ("pendiente", "confirmada")


@pytest.fixture
def cliente(supabase):
    return supabase.crear_fila_cliente(nombre="Lucía Ferrer")


def ficha(cliente):
    return f"/clientes/{cliente['id']}"


def ruta_alta(cliente):
    return f"{ficha(cliente)}/citas"


def ruta_estado(cliente, cita):
    return f"{ficha(cliente)}/citas/{cita['id']}/estado"


def ruta_recordatorio(cliente, cita):
    return f"{ficha(cliente)}/citas/{cita['id']}/recordatorio"


def citas(supabase):
    return supabase.tablas["citas"]


def formulario(**cambios):
    return {
        "cita-fecha_hora": "2027-01-15T10:30",
        "cita-motivo": "vacuna",
        "cita-mascota_id": "",
        **cambios,
    }


# --- Ficha --------------------------------------------------------------------


def test_la_ficha_lista_sus_citas(logueado, supabase, cliente):
    nala = supabase.crear_fila_mascota(cliente["id"], nombre="Nala")
    supabase.crear_fila_cita(
        cliente["id"], mascota_id=nala["id"], motivo="revision",
        fecha_hora="2027-02-03T09:15:00",
    )

    pagina = logueado.get(ficha(cliente)).text

    assert "<h2>Citas</h2>" in pagina
    assert "03/02/2027 09:15" in pagina
    assert "Revisión · Nala" in pagina
    assert pagina.index("<h2>Mascotas</h2>") < pagina.index("<h2>Citas</h2>")
    assert pagina.index("<h2>Citas</h2>") < pagina.index("<h2>Notas</h2>")


def test_sin_citas(logueado, cliente):
    assert "no tiene citas" in logueado.get(ficha(cliente)).text


def test_solo_las_del_cliente(logueado, supabase, cliente):
    otro = supabase.crear_fila_cliente(nombre="Otro")
    supabase.crear_fila_cita(otro["id"], fecha_hora="2027-07-07T07:07:00")

    assert "07/07/2027" not in logueado.get(ficha(cliente)).text


def test_el_resumen_muestra_los_numeros_de_la_vista(logueado, supabase, cliente):
    supabase.crear_resumen(
        cliente["id"], visitas_ultimo_anio=11, visitas_anio_anterior=22,
        dias_sin_venir=33, canceladas=44, faltas_sin_avisar=55,
        recordatorios_sin_confirmar=66,
    )

    pagina = logueado.get(ficha(cliente)).text

    for numero in (11, 22, 33, 44, 55, 66):
        assert f"<dd>{numero}</dd>" in pagina


def test_sin_visitas_los_dias_salen_vacios(logueado, supabase, cliente):
    supabase.crear_resumen(cliente["id"], dias_sin_venir=None)

    pagina = logueado.get(ficha(cliente)).text

    assert "<dt>Días desde la última visita</dt><dd>—</dd>" in pagina


# --- Alta ---------------------------------------------------------------------


def test_alta(logueado, supabase, cliente):
    respuesta = logueado.post(ruta_alta(cliente), data=formulario())

    assert respuesta.location == ficha(cliente)
    [cita] = citas(supabase)
    assert cita["cliente_id"] == cliente["id"]
    assert cita["fecha_hora"] == "2027-01-15T10:30:00"
    assert cita["motivo"] == "vacuna"
    assert cita["mascota_id"] is None
    assert cita["estado"] == "pendiente"
    assert cita["recordatorio_enviado"] is False


def test_alta_con_mascota(logueado, supabase, cliente):
    nala = supabase.crear_fila_mascota(cliente["id"])

    logueado.post(
        ruta_alta(cliente), data=formulario(**{"cita-mascota_id": str(nala["id"])})
    )

    assert citas(supabase)[0]["mascota_id"] == nala["id"]


def test_no_admite_la_mascota_de_otro_cliente(logueado, supabase, cliente):
    otro = supabase.crear_fila_cliente(nombre="Otro")
    ajena = supabase.crear_fila_mascota(otro["id"])

    respuesta = logueado.post(
        ruta_alta(cliente), data=formulario(**{"cita-mascota_id": str(ajena["id"])})
    )

    assert respuesta.status_code == 200
    assert citas(supabase) == []


@pytest.mark.parametrize(
    "cambios",
    [
        {"cita-fecha_hora": ""},
        {"cita-fecha_hora": "mañana"},
        {"cita-fecha_hora": "0202-01-15T10:30"},
        {"cita-motivo": "peluqueria"},
    ],
)
def test_alta_no_valida(logueado, supabase, cliente, cambios):
    respuesta = logueado.post(ruta_alta(cliente), data=formulario(**cambios))

    assert respuesta.status_code == 200
    assert 'aria-invalid="true"' in respuesta.text
    assert citas(supabase) == []


def test_alta_en_un_cliente_que_no_existe(logueado, supabase):
    respuesta = logueado.post(f"/clientes/{NADIE}/citas", data=formulario())

    assert respuesta.status_code == 404
    assert citas(supabase) == []


# --- Estados ------------------------------------------------------------------


@pytest.mark.parametrize(
    "antes, despues",
    [("pendiente", "confirmada")]
    + [(a, c) for a in ABIERTOS for c in CERRADOS]
    + [(c, "pendiente") for c in CERRADOS],  # Deshacer
)
def test_cambios_de_estado_permitidos(logueado, supabase, cliente, antes, despues):
    cita = supabase.crear_fila_cita(cliente["id"], estado=antes)

    respuesta = logueado.post(ruta_estado(cliente, cita), data={"estado": despues})

    assert respuesta.location == ficha(cliente)
    assert citas(supabase)[0]["estado"] == despues


@pytest.mark.parametrize(
    "antes, despues",
    [("confirmada", "pendiente"), ("cancelada", "realizada"),
     ("realizada", "confirmada"), ("no_vino", "cancelada")],
)
def test_cambios_de_estado_no_permitidos(logueado, supabase, cliente, antes, despues):
    cita = supabase.crear_fila_cita(cliente["id"], estado=antes)

    respuesta = logueado.post(
        ruta_estado(cliente, cita), data={"estado": despues}, follow_redirects=True
    )

    assert "ya había cambiado" in respuesta.text
    assert citas(supabase)[0]["estado"] == antes


def test_estado_desconocido(logueado, supabase, cliente):
    cita = supabase.crear_fila_cita(cliente["id"])

    respuesta = logueado.post(ruta_estado(cliente, cita), data={"estado": "borrada"})

    assert respuesta.status_code == 400
    assert citas(supabase)[0]["estado"] == "pendiente"


def test_cancelar_no_borra_nada(logueado, supabase, cliente):
    cita = supabase.crear_fila_cita(cliente["id"])

    logueado.post(ruta_estado(cliente, cita), data={"estado": "cancelada"})

    assert len(citas(supabase)) == 1
    assert supabase.tablas["clientes"] == [cliente]


def test_deshacer_conserva_el_recordatorio(logueado, supabase, cliente):
    cita = supabase.crear_fila_cita(
        cliente["id"], estado="cancelada", recordatorio_enviado=True, contesto=True
    )

    logueado.post(ruta_estado(cliente, cita), data={"estado": "pendiente"})

    assert citas(supabase)[0]["recordatorio_enviado"] is True
    assert citas(supabase)[0]["contesto"] is True


def botones(pagina):
    return [
        texto
        for texto in ("Confirmada", "Realizada", "Cancelar", "No vino", "Deshacer")
        if f">{texto}</button>" in pagina
    ]


@pytest.mark.parametrize(
    "estado, esperados",
    [
        ("pendiente", ["Confirmada", "Realizada", "Cancelar", "No vino"]),
        ("confirmada", ["Realizada", "Cancelar", "No vino"]),
        ("realizada", ["Deshacer"]),
        ("cancelada", ["Deshacer"]),
        ("no_vino", ["Deshacer"]),
    ],
)
def test_botones_segun_el_estado(logueado, supabase, cliente, estado, esperados):
    supabase.crear_fila_cita(cliente["id"], estado=estado)

    assert botones(logueado.get(ficha(cliente)).text) == esperados


# --- Recordatorio -------------------------------------------------------------


def test_recordatorio_enviado_y_contestado(logueado, supabase, cliente):
    cita = supabase.crear_fila_cita(cliente["id"])
    ruta = ruta_recordatorio(cliente, cita)
    pagina = logueado.get(ficha(cliente)).text
    assert ">Recordatorio enviado</button>" in pagina
    assert ">Ha contestado</button>" not in pagina

    logueado.post(ruta, data={"paso": "enviado"})
    pagina = logueado.get(ficha(cliente)).text
    assert ">Recordatorio enviado</button>" not in pagina
    assert ">Ha contestado</button>" in pagina

    logueado.post(ruta, data={"paso": "contesto"})
    assert citas(supabase)[0]["contesto"] is True
    assert ">Ha contestado</button>" not in logueado.get(ficha(cliente)).text


def test_no_puede_contestar_sin_recordatorio(logueado, supabase, cliente):
    cita = supabase.crear_fila_cita(cliente["id"])

    logueado.post(ruta_recordatorio(cliente, cita), data={"paso": "contesto"})

    assert citas(supabase)[0]["contesto"] is False


def test_en_una_cita_cerrada_no_se_toca_el_recordatorio(logueado, supabase, cliente):
    cita = supabase.crear_fila_cita(cliente["id"], estado="cancelada")

    logueado.post(ruta_recordatorio(cliente, cita), data={"paso": "enviado"})

    assert citas(supabase)[0]["recordatorio_enviado"] is False


def test_paso_desconocido(logueado, supabase, cliente):
    cita = supabase.crear_fila_cita(cliente["id"])

    respuesta = logueado.post(
        ruta_recordatorio(cliente, cita), data={"paso": "otro"}
    )

    assert respuesta.status_code == 400


# --- Seguridad ----------------------------------------------------------------


@pytest.mark.parametrize(
    "ruta, datos",
    [(ruta_estado, {"estado": "cancelada"}), (ruta_recordatorio, {"paso": "enviado"})],
)
def test_no_toca_la_cita_de_otro_cliente(logueado, supabase, cliente, ruta, datos):
    otro = supabase.crear_fila_cliente(nombre="Otro")
    cita = supabase.crear_fila_cita(otro["id"])
    antes = dict(cita)

    respuesta = logueado.post(ruta(cliente, cita), data=datos)

    assert respuesta.status_code == 404
    assert citas(supabase) == [antes]


def rutas_de_cambio(cliente, cita):
    return (
        (ruta_alta(cliente), formulario()),
        (ruta_estado(cliente, cita), {"estado": "cancelada"}),
        (ruta_recordatorio(cliente, cita), {"paso": "enviado"}),
    )


def test_sin_sesion(client, supabase, cliente):
    cita = supabase.crear_fila_cita(cliente["id"])
    antes = dict(cita)

    for ruta, datos in rutas_de_cambio(cliente, cita):
        assert client.post(ruta, data=datos).location.startswith("/login")

    assert citas(supabase) == [antes]


def test_exige_csrf(app, logueado, supabase, cliente):
    cita = supabase.crear_fila_cita(cliente["id"])
    antes = dict(cita)
    app.config["WTF_CSRF_ENABLED"] = True

    for ruta, datos in rutas_de_cambio(cliente, cita):
        assert logueado.post(ruta, data=datos).status_code == 400

    assert citas(supabase) == [antes]


def test_con_el_token_de_la_ficha_funciona(app, logueado, supabase, cliente):
    supabase.crear_fila_cita(cliente["id"])
    app.config["WTF_CSRF_ENABLED"] = True
    pagina = logueado.get(ficha(cliente)).text
    token = pagina.split('name="cita-csrf_token" type="hidden" value="')[1]

    logueado.post(
        ruta_alta(cliente),
        data=formulario(**{"cita-csrf_token": token.split('"')[0]}),
        headers={"Referer": "https://localhost/"},
    )

    assert len(citas(supabase)) == 2


def test_solo_por_post(logueado, supabase, cliente):
    cita = supabase.crear_fila_cita(cliente["id"])

    for ruta, _ in rutas_de_cambio(cliente, cita):
        assert logueado.get(ruta).status_code == 405


def test_los_cambios_no_dejan_datos_en_los_registros(
    logueado, supabase, cliente, caplog
):
    caplog.set_level(logging.DEBUG)

    logueado.post(ruta_alta(cliente), data=formulario())

    assert "Lucía" not in caplog.text


# --- Definiciones ---------------------------------------------------------------


@pytest.mark.parametrize(
    "numero",
    [
        "Visitas del último año",
        "Visitas del año anterior",
        "Días desde la última visita",
        "Canceladas",
        "Faltas sin avisar",
        "Recordatorios sin confirmar",
    ],
)
def test_el_readme_define_cada_numero(numero):
    assert f"\n| {numero} |" in README.read_text(encoding="utf-8")
