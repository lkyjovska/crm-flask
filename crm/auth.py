"""Login, logout y renovación de la sesión con Supabase Auth.

`login_required` solo decide qué pantalla se muestra. La autorización real la
hacen las políticas RLS de la base de datos.
"""

import time
from functools import wraps
from urllib.parse import urlsplit

import httpx
from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from postgrest.exceptions import APIError
from supabase_auth.errors import AuthError, AuthRetryableError, AuthUnknownError

from crm.db import nuevo_cliente
from crm.errores import tipo_original
from crm.forms import LoginForm

bp = Blueprint("auth", __name__)

# Segundos antes de la caducidad en los que ya se renueva el token.
MARGEN_RENOVACION = 60
SIN_CONEXION = "No se pudo conectar con el servicio. Inténtalo de nuevo."
SERVICIO_OCUPADO = "El servicio está ocupado. Espera un momento y vuelve a intentarlo."


def guardar_sesion(datos, email):
    session["access_token"] = datos.access_token
    session["refresh_token"] = datos.refresh_token
    session["expira_en"] = datos.expires_at
    session["email"] = email


def destino_seguro(destino):
    """Solo rutas internas, para evitar redirecciones a otros sitios."""
    # `//sitio` y `////sitio` los trata el navegador como otro dominio.
    if (
        not destino
        or not destino.startswith("/")
        or destino.startswith("//")
        or "\\" in destino
    ):
        return url_for("clientes.lista")
    if any(ord(caracter) < 32 for caracter in destino):
        return url_for("clientes.lista")
    partes = urlsplit(destino)
    if partes.scheme or partes.netloc:
        return url_for("clientes.lista")
    return destino


def cerrar_en_supabase(access_token):
    """Revoca la sesión. Si falla, la cookie se borra igualmente."""
    try:
        nuevo_cliente().auth.admin.sign_out(access_token, "local")
    except (AuthError, httpx.HTTPError) as error:
        current_app.logger.warning(
            "No se pudo revocar la sesión en Supabase: %s", tipo_original(error)
        )


def caduca_pronto():
    return session.get("expira_en", 0) - time.time() < MARGEN_RENOVACION


def token_para_salir():
    """Supabase no anula una sesión con un token caducado: antes se renueva.

    Si no se puede renovar, se intenta con el que hay.
    """
    if not caduca_pronto():
        return session["access_token"]
    try:
        respuesta = nuevo_cliente().auth.refresh_session(session["refresh_token"])
    except (AuthError, httpx.HTTPError) as error:
        current_app.logger.warning(
            "No se pudo renovar para salir: %s", tipo_original(error)
        )
        return session["access_token"]
    return respuesta.session.access_token


def es_pasajero(fallo):
    """Fallos que no dicen que la sesión sea inválida: 429, 5xx o ilegibles."""
    estado = getattr(fallo, "status", None) or 0
    return isinstance(fallo, AuthUnknownError) or estado == 429 or estado >= 500


def login_required(vista):
    @wraps(vista)
    def envoltura(*args, **kwargs):
        if "access_token" not in session:
            # Solo la ruta: los parámetros pueden llevar datos personales.
            siguiente = request.path if request.method == "GET" else None
            return redirect(url_for("auth.login", next=siguiente))

        if caduca_pronto():
            try:
                respuesta = nuevo_cliente().auth.refresh_session(
                    session["refresh_token"]
                )
            except (AuthRetryableError, httpx.HTTPError) as fallo:
                current_app.logger.error(
                    "No se pudo renovar la sesión: %s", tipo_original(fallo)
                )
                abort(503, SIN_CONEXION)
            except AuthError as fallo:
                if es_pasajero(fallo):
                    current_app.logger.error(
                        "No se pudo renovar la sesión: %s", tipo_original(fallo)
                    )
                    abort(503, SERVICIO_OCUPADO)
                session.clear()
                flash("Tu sesión ha caducado. Vuelve a entrar.")
                return redirect(url_for("auth.login"))
            guardar_sesion(respuesta.session, session.get("email"))

        return vista(*args, **kwargs)

    return envoltura


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET" and "access_token" in session:
        return redirect(url_for("clientes.lista"))

    form = LoginForm()
    error = None
    if form.validate_on_submit():
        try:
            respuesta = nuevo_cliente().auth.sign_in_with_password(
                {"email": form.email.data, "password": form.password.data}
            )
            token = respuesta.session.access_token
            autorizado = (
                nuevo_cliente(token)
                .table("personal")
                .select("user_id")
                .eq("user_id", respuesta.user.id)
                .limit(1)
                .execute()
                .data
            )
        except (AuthRetryableError, httpx.HTTPError, APIError) as fallo:
            current_app.logger.error("Fallo en el login: %s", tipo_original(fallo))
            error = SIN_CONEXION
        except AuthError as fallo:
            if getattr(fallo, "status", None) == 429:
                error = "Demasiados intentos. Espera un momento."
            else:
                error = "Correo o contraseña incorrectos."
        else:
            if autorizado:
                session.clear()
                guardar_sesion(respuesta.session, respuesta.user.email)
                return redirect(destino_seguro(request.args.get("next")))
            cerrar_en_supabase(token)
            error = "Tu cuenta no está autorizada para usar este CRM."

    return render_template("login.html", form=form, error=error)


@bp.post("/logout")
def logout():
    if "access_token" in session:
        cerrar_en_supabase(token_para_salir())
    session.clear()
    flash("Has cerrado la sesión.")
    return redirect(url_for("auth.login"))
