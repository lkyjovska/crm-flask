import re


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
