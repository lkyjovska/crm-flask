"""Riesgo de abandono de un cliente, calculado por una API externa.

A la API solo van ocho números: nunca el nombre, el correo, el teléfono ni el
identificador. Ningún fallo suyo puede romper la ficha, y en el registro solo
queda el tipo de fallo (ni la clave, ni la dirección, ni los datos).
"""

import json
import threading
import time

import httpx
from flask import current_app

from crm.errores import tipo_original

ESPERA = 2  # segundos, para toda la consulta
TAMANO_MAXIMO = 16 * 1024  # de la respuesta
RECOMENDACIONES = {
    "bajo": "Nada especial.",
    "medio": "Enviar un mensaje.",
    "alto": "Llamar por teléfono.",
}
# Únicos equipos a los que se puede llamar por http://, sin cifrar.
ESTE_EQUIPO = ("localhost", "127.0.0.1")
# Nombre que espera la API -> columna de la vista `resumen_citas`.
DE_LA_VISTA = {
    "visitas_ultimo_anio": "visitas_ultimo_anio",
    "visitas_anio_anterior": "visitas_anio_anterior",
    "dias_ultima_visita": "dias_sin_venir",
    "citas_canceladas": "canceladas",
    "faltas_sin_avisar": "faltas_sin_avisar",
    "recordatorios_sin_confirmar": "recordatorios_sin_confirmar",
}
NO_DISPONIBLE = {"estado": "no_disponible"}
SIN_VISITAS = {"estado": "sin_visitas"}


class FalloDeRiesgo(Exception):
    """El mensaje es fijo y sin datos: se puede escribir en el registro."""


def riesgo_de_abandono(resumen, num_mascotas, num_notas):
    """Lo que pinta el recuadro de la ficha. No lanza excepciones."""
    try:
        if resumen is None:
            raise FalloDeRiesgo("sin resumen de citas")
        if resumen["dias_sin_venir"] is None:  # ninguna visita
            return SIN_VISITAS
        datos = {campo: int(resumen[col]) for campo, col in DE_LA_VISTA.items()}
        datos.update(num_mascotas=num_mascotas, num_notas=num_notas)
        url = current_app.config.get("RIESGO_URL")
        token = current_app.config.get("RIESGO_TOKEN")
        if not url or not token:
            raise FalloDeRiesgo("faltan variables de entorno")
        return interpretar(consultar(url, token, datos))
    except FalloDeRiesgo as fallo:
        current_app.logger.warning("Riesgo no disponible: %s", fallo)
    except Exception as error:  # noqa: BLE001  (la ficha se abre pase lo que pase)
        current_app.logger.warning("Riesgo no disponible: %s", tipo_original(error))
    return NO_DISPONIBLE


def consultar(url, token, datos):
    """Cuerpo de la respuesta. Nunca hace esperar más de ESPERA segundos.

    El `timeout` de httpx vale para cada operación, no para el total: una
    respuesta a cuentagotas lo esquiva. Por eso la petición va en otro hilo.
    """
    salida = []

    def pedir():
        try:
            salida.append((pedir_prediccion(url, token, datos), None))
        except Exception as error:  # noqa: BLE001  (se relanza fuera del hilo)
            salida.append((None, error))

    hilo = threading.Thread(target=pedir, daemon=True)
    hilo.start()
    hilo.join(ESPERA)
    if not salida:
        raise FalloDeRiesgo("tiempo agotado")
    cuerpo, error = salida[0]
    if error:
        raise error
    return cuerpo


def pedir_prediccion(url, token, datos):
    # Se analiza con httpx, que es quien envía: así los dos ven el mismo equipo.
    destino = httpx.URL(url)
    local = destino.scheme == "http" and destino.host in ESTE_EQUIPO
    if destino.scheme != "https" and not local:
        raise FalloDeRiesgo("dirección no permitida")
    limite = time.monotonic() + ESPERA
    with httpx.stream(
        "POST",
        url.rstrip("/") + "/predecir",
        headers={"Authorization": f"Bearer {token}"},
        json=datos,
        timeout=ESPERA,
        trust_env=not local,  # un proxy del entorno vería la clave sin cifrar
    ) as respuesta:  # no sigue redirecciones: la clave no viaja a otro sitio
        if respuesta.status_code != 200:
            raise FalloDeRiesgo(f"respuesta HTTP {respuesta.status_code}")
        cuerpo = b""
        for trozo in respuesta.iter_bytes():
            cuerpo += trozo
            if len(cuerpo) > TAMANO_MAXIMO:
                raise FalloDeRiesgo("respuesta demasiado grande")
            # Para que el hilo abandonado no siga leyendo indefinidamente.
            if time.monotonic() > limite:
                raise FalloDeRiesgo("tiempo agotado")
    return cuerpo


def es_texto(valor, largo):
    return isinstance(valor, str) and 0 < len(valor) <= largo


def interpretar(cuerpo):
    """Comprueba lo que se va a pintar; el resto de la respuesta se ignora."""
    respuesta = json.loads(cuerpo)
    probabilidad = respuesta["probabilidad"]
    nivel = respuesta["nivel"]
    motivos = respuesta["motivos"]
    version = respuesta["version"]
    valida = (
        type(probabilidad) in (int, float)  # `true` no es un número
        and 0 <= probabilidad <= 1  # descarta también NaN e infinito
        and nivel in tuple(RECOMENDACIONES)
        and isinstance(motivos, list)
        and len(motivos) <= 10
        and all(es_texto(motivo, 200) for motivo in motivos)
        and es_texto(version, 100)
    )
    if not valida:
        raise FalloDeRiesgo("respuesta no válida")
    return {
        "estado": "calculado",
        "porcentaje": int(probabilidad * 100 + 0.5),
        "nivel": nivel,
        "motivos": motivos,
        "recomendacion": RECOMENDACIONES[nivel],
        "version": version,
    }
