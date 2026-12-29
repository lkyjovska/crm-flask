"""El recuadro «Riesgo de abandono», contra una API falsa en este mismo equipo."""

import json
import logging
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx
import pytest

from crm.config import cargar_config

RAIZ = Path(__file__).resolve().parent.parent
TOKEN = "token-de-prueba-que-no-debe-verse"
NO_DISPONIBLE = "Riesgo no disponible ahora"
SIN_VISITAS = "Aún no hay visitas para calcularlo"
AVISO = "Es una estimación para ayudar. Decide siempre una persona."
RESPUESTA = {
    "probabilidad": 0.685,
    "nivel": "alto",
    "motivos": ["2 faltas sin avisar"],
    "faltan": ["tipo"],
    "version": "abandono-46976f3e",
}
ENTORNO = {
    "SUPABASE_URL": "https://ejemplo.supabase.co",
    "SUPABASE_KEY": "sb_publishable_prueba",
    "FLASK_SECRET_KEY": "prueba-prueba-prueba-prueba-prueba",
}


class ApiFalsa:
    """Lo que responde el servidor y lo que ha recibido."""

    def __init__(self):
        self.url = ""
        self.peticiones = []
        self.estado = 200
        self.cuerpo = json.dumps(RESPUESTA).encode()
        self.cabeceras = {}
        self.espera = 0  # segundos antes de responder
        self.goteo = 0  # segundos entre byte y byte del cuerpo
        self.parar = threading.Event()


@pytest.fixture
def api(app):
    falsa = ApiFalsa()

    class Manejador(BaseHTTPRequestHandler):
        def do_POST(self):
            largo = int(self.headers.get("Content-Length", 0))
            falsa.peticiones.append(
                {
                    "ruta": self.path,
                    "autorizacion": self.headers.get("Authorization"),
                    "cuerpo": self.rfile.read(largo),
                }
            )
            falsa.parar.wait(falsa.espera)
            try:
                self.send_response(falsa.estado)
                for nombre, valor in falsa.cabeceras.items():
                    self.send_header(nombre, valor)
                self.send_header("Content-Length", str(len(falsa.cuerpo)))
                self.end_headers()
                if not falsa.goteo:
                    self.wfile.write(falsa.cuerpo)
                    return
                for byte in falsa.cuerpo:
                    self.wfile.write(bytes([byte]))
                    self.wfile.flush()
                    if falsa.parar.wait(falsa.goteo):
                        return
            except OSError:
                pass  # la app ha dejado de esperar

        def log_message(self, *args):
            pass

    servidor = ThreadingHTTPServer(("127.0.0.1", 0), Manejador)
    servidor.daemon_threads = True
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    falsa.url = f"http://127.0.0.1:{servidor.server_port}"
    app.config.update(RIESGO_URL=falsa.url, RIESGO_TOKEN=TOKEN)
    yield falsa
    falsa.parar.set()
    servidor.shutdown()
    servidor.server_close()


@pytest.fixture
def cliente(supabase):
    fila = supabase.crear_fila_cliente(
        nombre="Lucía Ferrer", email="lucia@example.com", telefono="600111222",
        empresa="Panadería Sol",
    )
    supabase.crear_resumen(
        fila["id"], visitas_ultimo_anio=3, visitas_anio_anterior=5,
        dias_sin_venir=40, canceladas=1, faltas_sin_avisar=2,
        recordatorios_sin_confirmar=4,
    )
    return fila


def ficha(cliente):
    return f"/clientes/{cliente['id']}"


def recuadro(pagina):
    """El trozo de la ficha que ocupa el recuadro."""
    inicio = pagina.index('<section class="riesgo')
    return pagina[inicio : pagina.index("</section>", inicio)]


def abrir(navegador, cliente):
    respuesta = navegador.get(ficha(cliente))
    assert respuesta.status_code == 200
    assert "<h2>Citas</h2>" in respuesta.text
    assert "<h2>Notas</h2>" in respuesta.text
    return respuesta.text


# --- Lo que se envía ----------------------------------------------------------


def test_envia_solo_los_ocho_numeros(logueado, supabase, cliente, api):
    for nombre in ("Nala", "Toby"):
        supabase.crear_fila_mascota(cliente["id"], nombre=nombre)
    supabase.tablas["notas"].extend(
        {
            "id": i,
            "cliente_id": cliente["id"],
            "texto": "Texto privado de la nota",
            "creado_en": "2026-02-03T10:00:00+00:00",
        }
        for i in range(3)
    )

    abrir(logueado, cliente)

    [peticion] = api.peticiones
    assert peticion["ruta"] == "/predecir"
    assert peticion["autorizacion"] == f"Bearer {TOKEN}"
    enviado = json.loads(peticion["cuerpo"])
    assert enviado == {
        "num_mascotas": 2,
        "visitas_ultimo_anio": 3,
        "visitas_anio_anterior": 5,
        "dias_ultima_visita": 40,
        "citas_canceladas": 1,
        "faltas_sin_avisar": 2,
        "recordatorios_sin_confirmar": 4,
        "num_notas": 3,
    }
    assert all(type(valor) is int for valor in enviado.values())


@pytest.mark.parametrize("barra", ["", "/"])
def test_la_direccion_admite_barra_final(app, logueado, cliente, api, barra):
    app.config["RIESGO_URL"] = api.url + barra

    abrir(logueado, cliente)

    assert [p["ruta"] for p in api.peticiones] == ["/predecir"]


def test_sin_visitas_no_se_consulta(logueado, supabase, api):
    nuevo = supabase.crear_fila_cliente(nombre="Recién llegado")
    supabase.crear_resumen(nuevo["id"], dias_sin_venir=None, faltas_sin_avisar=2)

    pagina = abrir(logueado, nuevo)

    assert SIN_VISITAS in recuadro(pagina)
    assert NO_DISPONIBLE not in pagina
    assert api.peticiones == []


def test_una_visita_hoy_si_se_consulta(logueado, supabase, api):
    nuevo = supabase.crear_fila_cliente(nombre="Vino hoy")
    supabase.crear_resumen(nuevo["id"], dias_sin_venir=0)

    abrir(logueado, nuevo)

    assert len(api.peticiones) == 1


def test_sin_fila_de_resumen_no_se_inventan_numeros(logueado, supabase, api):
    raro = supabase.crear_fila_cliente(nombre="Sin resumen")

    assert NO_DISPONIBLE in recuadro(abrir(logueado, raro))
    assert api.peticiones == []


# --- Lo que se ve -------------------------------------------------------------


def test_el_recuadro_va_encima_de_las_citas(logueado, cliente, api):
    pagina = abrir(logueado, cliente)

    assert pagina.index("<h2>Mascotas</h2>") < pagina.index("Riesgo de abandono")
    assert pagina.index("Riesgo de abandono") < pagina.index("<h2>Citas</h2>")


@pytest.mark.parametrize(
    "nivel, texto, recomendacion",
    [
        ("bajo", "Riesgo bajo", "Nada especial"),
        ("medio", "Riesgo medio", "Enviar un mensaje"),
        ("alto", "Riesgo alto", "Llamar por teléfono"),
    ],
)
def test_cada_nivel(logueado, cliente, api, nivel, texto, recomendacion):
    api.cuerpo = json.dumps({**RESPUESTA, "nivel": nivel}).encode()

    caja = recuadro(abrir(logueado, cliente))

    assert f"riesgo-{nivel}" in caja  # el color
    assert texto in caja  # y el texto
    assert recomendacion in caja
    assert "69 %" in caja
    assert "<li>2 faltas sin avisar</li>" in caja
    assert AVISO in caja
    assert "abandono-46976f3e" in caja


@pytest.mark.parametrize(
    "probabilidad, porcentaje",
    [(0, "0 %"), (1, "100 %"), (0.004, "0 %"), (0.5, "50 %")],
)
def test_porcentaje(logueado, cliente, api, probabilidad, porcentaje):
    api.cuerpo = json.dumps({**RESPUESTA, "probabilidad": probabilidad}).encode()

    assert f">{porcentaje}<" in recuadro(abrir(logueado, cliente))


def test_sin_motivos_no_hay_lista_vacia(logueado, cliente, api):
    api.cuerpo = json.dumps({**RESPUESTA, "motivos": []}).encode()

    caja = recuadro(abrir(logueado, cliente))

    assert "69 %" in caja
    assert "<ul" not in caja


def test_el_texto_de_la_api_se_escapa(logueado, cliente, api):
    malo = "<script>alert(1)</script>"
    api.cuerpo = json.dumps(
        {**RESPUESTA, "motivos": [malo], "version": malo}
    ).encode()

    assert "<script>" not in abrir(logueado, cliente)


def test_la_version_va_en_un_desplegable_cerrado(logueado, cliente, api):
    caja = recuadro(abrir(logueado, cliente))

    visible, desplegable = caja.split("<details>")  # sin `open`: cerrado
    desplegable, despues = desplegable.split("</details>")
    assert "<summary>Detalles técnicos</summary>" in desplegable
    assert "abandono-46976f3e" in desplegable
    assert "abandono-46976f3e" not in visible + despues
    assert AVISO in visible


# --- Fallos -------------------------------------------------------------------


def comprobar_fallo(navegador, cliente, caplog):
    caplog.set_level(logging.DEBUG)

    pagina = abrir(navegador, cliente)

    caja = recuadro(pagina)
    assert NO_DISPONIBLE in caja
    assert "%" not in caja
    assert TOKEN not in pagina
    registro = caplog.text
    for dato in (TOKEN, cliente["id"], "Lucía", "num_mascotas", "Traceback"):
        assert dato not in registro
    avisos = [r for r in caplog.records if r.name == "app"]
    assert len(avisos) == 1
    return avisos[0].getMessage()


@pytest.mark.parametrize("estado", [201, 401, 404, 422, 500, 503])
def test_codigo_de_error(logueado, cliente, api, caplog, estado):
    api.estado = estado

    assert str(estado) in comprobar_fallo(logueado, cliente, caplog)


def test_no_sigue_redirecciones(logueado, cliente, api, caplog):
    api.estado = 307
    api.cabeceras = {"Location": f"{api.url}/otro"}

    comprobar_fallo(logueado, cliente, caplog)

    assert [p["ruta"] for p in api.peticiones] == ["/predecir"]


def sin(campo):
    return {k: v for k, v in RESPUESTA.items() if k != campo}


def con(**cambios):
    return {**RESPUESTA, **cambios}


@pytest.mark.parametrize(
    "cuerpo",
    [
        b"",
        b"<html>Bad gateway</html>",
        b"\xff\xfe",
        b"[1, 2]",
        b"null",
        b'"alto"',
        b"[" * 20_000 + b"]" * 20_000,
        b"x" * 200_000,
        sin("probabilidad"),
        sin("nivel"),
        sin("motivos"),
        sin("version"),
        con(probabilidad="0.5"),
        con(probabilidad=True),
        con(probabilidad=None),
        con(probabilidad=-0.1),
        con(probabilidad=1.01),
        con(probabilidad=float("nan")),
        con(probabilidad=float("inf")),
        con(probabilidad=10**400),
        con(nivel="altísimo"),
        con(nivel=["alto"]),
        con(motivos="2 faltas"),
        con(motivos=[1]),
        con(motivos=["x"] * 50),
        con(motivos=["x" * 1000]),
        con(version=3),
        con(version=""),
        con(version="x" * 1000),
    ],
    ids=lambda c: repr(c)[:40],
)
def test_respuesta_rara(logueado, cliente, api, caplog, cuerpo):
    api.cuerpo = cuerpo if isinstance(cuerpo, bytes) else json.dumps(cuerpo).encode()

    comprobar_fallo(logueado, cliente, caplog)


@pytest.mark.parametrize("lentitud", [{"espera": 5}, {"goteo": 0.3}])
def test_no_espera_mas_de_dos_segundos(logueado, cliente, api, caplog, lentitud):
    vars(api).update(lentitud)
    antes = time.monotonic()

    comprobar_fallo(logueado, cliente, caplog)

    assert time.monotonic() - antes < 3


@pytest.mark.parametrize(
    "cambios",
    [
        {"RIESGO_URL": ""},
        {"RIESGO_TOKEN": ""},
        {"RIESGO_URL": "no es una dirección"},
        {"RIESGO_URL": "ftp://127.0.0.1"},
        {"RIESGO_URL": "http://127.0.0.1:1"},  # nadie escucha
        {"RIESGO_URL": "http://[mal"},
        {"RIESGO_TOKEN": f"{TOKEN}\notra-linea"},
        {"RIESGO_TOKEN": f"{TOKEN}ñ€"},
    ],
    ids=["sin-url", "sin-clave", "texto", "ftp", "caida", "rota", "salto", "rara"],
)
def test_configuracion_que_falla(app, logueado, cliente, api, caplog, cambios):
    app.config.update(cambios)

    comprobar_fallo(logueado, cliente, caplog)


def test_datos_imposibles_en_la_vista(logueado, supabase, cliente, api, caplog):
    supabase.tablas["resumen_citas"][0]["canceladas"] = None

    caplog.set_level(logging.DEBUG)

    assert NO_DISPONIBLE in recuadro(abrir(logueado, cliente))
    assert api.peticiones == []


# --- Solo https, salvo en este mismo equipo -----------------------------------


@pytest.fixture
def envios(monkeypatch):
    """Lo que se intenta enviar, sin salir a la red."""
    hechos = []

    def stream(metodo, url, **opciones):
        hechos.append({"url": url, **opciones})
        raise httpx.ConnectError("sin red")

    monkeypatch.setattr(httpx, "stream", stream)
    return hechos


@pytest.mark.parametrize(
    "url",
    [
        "http://riesgo.example",
        "HTTP://riesgo.example",
        "http://192.168.1.10:8000",
        "http://host.docker.internal:8000",
        "http://0.0.0.0:8000",
        "http://[::1]:8000",
        "http://127.0.0.2:8000",
        "http://localhost.example",
        "http://127.0.0.1.example",
        "http://127.0.0.1@riesgo.example",
        "http://localhost:80@riesgo.example",
        "riesgo.example",
    ],
)
def test_una_url_sin_https_no_recibe_la_clave(
    app, logueado, cliente, envios, caplog, url
):
    app.config.update(RIESGO_URL=url, RIESGO_TOKEN=TOKEN)

    aviso = comprobar_fallo(logueado, cliente, caplog)

    assert envios == []  # ni la clave ni los números
    assert aviso == "Riesgo no disponible: dirección no permitida"
    assert "riesgo.example" not in caplog.text


@pytest.mark.parametrize(
    "url",
    [
        "https://riesgo.example",
        "HTTPS://riesgo.example",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ],
)
def test_direcciones_permitidas(app, logueado, cliente, envios, url):
    app.config.update(RIESGO_URL=url, RIESGO_TOKEN=TOKEN)

    abrir(logueado, cliente)

    [envio] = envios
    assert envio["headers"] == {"Authorization": f"Bearer {TOKEN}"}
    # Por http no se pasa por ningún proxy, que vería la clave.
    assert envio["trust_env"] is url.lower().startswith("https:")


# --- Formularios con errores --------------------------------------------------


@pytest.mark.parametrize("ruta", ["", "/citas"], ids=["nota", "cita"])
def test_con_errores_en_un_formulario_no_hay_riesgo(logueado, cliente, api, ruta):
    respuesta = logueado.post(ficha(cliente) + ruta, data={})

    assert respuesta.status_code == 200
    assert "<h2>Notas</h2>" in respuesta.text  # es la ficha repintada
    assert "Riesgo" not in respuesta.text
    assert api.peticiones == []


# --- Configuración y despliegue -----------------------------------------------


def test_las_variables_se_leen_del_entorno():
    config = cargar_config(
        {**ENTORNO, "RIESGO_URL": " https://riesgo.example ", "RIESGO_TOKEN": " t "}
    )

    assert config["RIESGO_URL"] == "https://riesgo.example"
    assert config["RIESGO_TOKEN"] == "t"


def test_la_app_arranca_sin_ellas():
    config = cargar_config(ENTORNO)

    assert config["RIESGO_URL"] == ""
    assert config["RIESGO_TOKEN"] == ""


@pytest.mark.parametrize("nombre", ["RIESGO_URL", "RIESGO_TOKEN"])
def test_el_readme_las_nombra_sin_valor(nombre):
    readme = (RAIZ / "README.md").read_text(encoding="utf-8")

    assert f"\n| `{nombre}` |" in readme
    assert f"{nombre}=" not in readme


def test_docker_pasa_al_contenedor_el_archivo_de_variables():
    compose = (RAIZ / "compose.yaml").read_text(encoding="utf-8")

    # Con env_file llegan todas; no hace falta nombrarlas una a una.
    assert "env_file:" in compose
    assert "RIESGO_" not in compose  # ningún valor que las pise
