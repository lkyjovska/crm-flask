"""Límite de intentos fallidos de inicio de sesión, por IP y correo.

La cuenta vive en Supabase (supabase/limite_login.sql) porque en Vercel no hay
memoria compartida entre peticiones. Allí solo llega un HMAC: ni IP ni correo.

Si el contador falla, se deja entrar: queda un aviso en el registro.
"""

import hashlib
import hmac
import ipaddress
import os

from flask import current_app, request

from crm.db import nuevo_cliente
from crm.errores import tipo_original

# Segundos que se espera al contador antes de seguir sin él.
ESPERA = 3


def direccion_del_visitante():
    """La IP según quien está delante de la app, nunca según el visitante."""
    if os.environ.get("VERCEL"):
        # La pone Vercel.
        cabecera = request.headers.get("X-Real-IP", "")
    elif current_app.config.get("PROXY_DE_CONFIANZA"):
        # Solo vale el último valor: es el que añade nuestro proxy.
        todas = ",".join(request.headers.getlist("X-Forwarded-For"))
        cabecera = todas.rsplit(",", 1)[-1]
    else:
        cabecera = ""
    return cabecera.strip() or request.remote_addr or ""


def red_del_visitante():
    """IPv4 entera; en IPv6, el bloque /64, que suele ser de un solo abonado."""
    texto = direccion_del_visitante()
    try:
        ip = ipaddress.ip_address(texto)
    except ValueError:
        return texto
    if ip.version == 4:
        return str(ip)
    if ip.ipv4_mapped:
        return str(ip.ipv4_mapped)
    return f"{ipaddress.IPv6Address(int(ip) >> 64 << 64)}/64"


def clave_de_intento(email):
    """HMAC de la pareja IP + correo: sin el secreto no se puede calcular."""
    mensaje = f"limite-login\x00{red_del_visitante()}\x00{email.lower()}"
    return hmac.new(
        current_app.config["SECRET_KEY"].encode(), mensaje.encode(), hashlib.sha256
    ).hexdigest()


def _llamar(funcion, parametros):
    cliente = nuevo_cliente(espera=ESPERA)
    return cliente.rpc(funcion, parametros).retry(False).execute().data


def _avisar(motivo):
    current_app.logger.warning("Fallo del contador de intentos: %s", motivo)


def pedir_intento(clave):
    """Apunta un intento antes de probar la contraseña.

    Devuelve 0 si está bloqueado, el número del intento si puede seguir, o None
    si el contador no funciona.
    """
    try:
        intento = _llamar("login_intento", {"p_clave": clave})
    except Exception as error:  # noqa: BLE001  (ningún fallo debe impedir entrar)
        _avisar(tipo_original(error))
        return None
    if not isinstance(intento, int):
        _avisar("respuesta inesperada")
        return None
    return intento


def _cambiar(funcion, parametros):
    try:
        _llamar(funcion, parametros)
    except Exception as error:  # noqa: BLE001
        _avisar(tipo_original(error))


def borrar_intentos(clave):
    """Tras entrar bien, la cuenta vuelve a cero."""
    _cambiar("login_acierto", {"p_clave": clave})


def descartar_intento(clave, intento):
    """Para intentos que no llegaron a comprobar la contraseña."""
    if intento:
        _cambiar("login_descartar", {"p_clave": clave, "p_id": intento})
