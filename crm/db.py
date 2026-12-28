"""Clientes de Supabase.

Nunca hay un cliente global: cada petición crea el suyo con el token de su
sesión, para que una instancia reutilizada no mezcle usuarios.
"""

from flask import current_app, g, session
from supabase import ClientOptions, create_client


def nuevo_cliente(access_token=None, espera=10):
    """Cliente nuevo. Sin token actúa como `anon`; con token, como el usuario."""
    crear = current_app.config.get("SUPABASE_FACTORY") or create_client
    opciones = ClientOptions(
        auto_refresh_token=False,
        persist_session=False,
        postgrest_client_timeout=espera,
    )
    cliente = crear(
        current_app.config["SUPABASE_URL"],
        current_app.config["SUPABASE_KEY"],
        options=opciones,
    )
    if access_token:
        cliente.postgrest.auth(access_token)
    return cliente


def db():
    """Cliente de la petición en curso, con el token del usuario."""
    if "supabase" not in g:
        g.supabase = nuevo_cliente(session.get("access_token"))
    return g.supabase
