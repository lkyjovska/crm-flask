import re
from xml.etree import ElementTree


def test_el_logo_es_favicon_y_esta_en_la_barra(client):
    pagina = client.get("/login").text

    assert '<link rel="icon" type="image/svg+xml" href="/img/logo.svg">' in pagina
    assert 'src="/img/logo.svg"' in pagina


def test_el_logo_es_un_svg_valido(client):
    respuesta = client.get("/img/logo.svg")

    assert respuesta.mimetype == "image/svg+xml"
    raiz = ElementTree.fromstring(respuesta.data)
    assert raiz.tag == "{http://www.w3.org/2000/svg}svg"


def test_la_entrada_muestra_el_logo_grande_y_el_nombre(client):
    pagina = client.get("/login").text

    assert "<h1>Huellas</h1>" in pagina
    assert 'width="144" height="144"' in pagina


def estilos_de(pagina):
    return re.findall(r'<link rel="stylesheet" href="([^"]+)"', pagina)


def test_las_hojas_de_estilo_se_sirven_desde_el_proyecto(client):
    estilos = estilos_de(client.get("/login").text)

    assert "/css/pico.min.css" in estilos
    for url in estilos:
        assert url.startswith("/") and not url.startswith("//")
        respuesta = client.get(url)
        assert respuesta.status_code == 200
        assert respuesta.mimetype == "text/css"


def test_ninguna_pagina_carga_recursos_externos(logueado):
    for ruta in ("/", "/clientes/nuevo"):
        assert not re.search(r'(href|src)="(https?:)?//', logueado.get(ruta).text)
