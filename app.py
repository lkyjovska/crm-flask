"""Punto de entrada: Vercel y `flask run` usan la variable `app`."""

import logging
import os
from pathlib import Path

import httpx
from flask import (
    Flask,
    flash,
    redirect,
    render_template,
    request,
    send_from_directory,
    session,
    url_for,
)
from flask_wtf import CSRFProtect
from flask_wtf.csrf import CSRFError
from postgrest.exceptions import APIError
from werkzeug.exceptions import HTTPException

from crm import auth, citas, clientes, mascotas
from crm.config import cargar_config
from crm.db import nuevo_cliente
from crm.errores import tipo_original

csrf = CSRFProtect()

# En INFO y DEBUG estas librerías escriben la dirección completa de cada petición
# a Supabase, que incluye lo que se busca (nombres, correos, teléfonos).
for libreria in ("httpx", "httpcore"):
    logging.getLogger(libreria).setLevel(logging.WARNING)

# Todo se carga desde el propio sitio y no hay JavaScript. `data:` es para los
# iconos que Pico.css lleva incrustados.
CSP = "; ".join(  # noqa: FLY002  (una directiva por línea se lee mejor)
    (
        "default-src 'none'",
        "style-src 'self'",
        "img-src 'self' data:",
        "form-action 'self'",
        "base-uri 'none'",
        "frame-ancestors 'none'",
    )
)
CABECERAS_DE_SEGURIDAD = {
    "Content-Security-Policy": CSP,
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
    # No `no-referrer`: en HTTPS la comprobación CSRF necesita esta cabecera.
    "Referrer-Policy": "same-origin",
    "Permissions-Policy": (
        "camera=(), microphone=(), geolocation=(), payment=(), usb=()"
    ),
}
# Vercel ya añade su HSTS; los navegadores la ignoran si llega por HTTP.
HSTS = "max-age=63072000"

# Códigos de PostgREST para un token caducado o no válido.
ERRORES_DE_SESION = ("PGRST301", "PGRST303")

MENSAJES = {
    404: "La página o el registro que buscas no existe.",
    405: "Esa operación no está permitida.",
    413: "Lo que has enviado es demasiado grande. Acórtalo y vuelve a intentarlo.",
    500: "Algo ha fallado. Inténtalo de nuevo.",
}


def create_app(config=None):
    app = Flask(__name__, static_folder=None)
    registrar_estaticos(app)
    app.config.from_mapping(cargar_config() if config is None else config)
    csrf.init_app(app)
    app.register_blueprint(auth.bp)
    app.register_blueprint(clientes.bp)
    app.register_blueprint(mascotas.bp)
    app.register_blueprint(citas.bp)
    registrar_errores(app)

    @app.get("/salud")
    def salud():
        return {"estado": "ok"}

    @app.get("/salud/datos")
    def salud_datos():
        """Comprueba que Supabase y su base de datos responden. No devuelve datos."""
        try:
            consulta = nuevo_cliente(espera=3).table("clientes").select("id").limit(1)
            consulta.retry(False).execute()
        except APIError as error:
            # 42501: la base de datos responde y niega el acceso a `anon`.
            if error.code != "42501":
                app.logger.error("Comprobación de datos: código %s", error.code)
                return {"estado": "error"}, 503
        except Exception as error:  # noqa: BLE001  (cualquier otro fallo es un 503)
            app.logger.error("Comprobación de datos: %s", tipo_original(error))
            return {"estado": "error"}, 503
        return {"estado": "ok"}

    @app.after_request
    def anadir_cabeceras(respuesta):
        respuesta.headers.update(CABECERAS_DE_SEGURIDAD)
        if not os.environ.get("VERCEL"):
            respuesta.headers["Strict-Transport-Security"] = HSTS
        archivo = request.endpoint == "estaticos" and respuesta.status_code < 400
        if request.endpoint != "salud" and not archivo:
            respuesta.headers["Cache-Control"] = "no-store"
        return respuesta

    return app


def registrar_estaticos(app):
    """Vercel sirve `public/` desde su CDN en la raíz, sin pasar por Flask.

    Esta ruta hace lo mismo en local. En Vercel, las cabeceras de estos
    archivos se definen en vercel.json.
    """
    publico = Path(app.root_path) / "public"

    @app.get("/<any(css, img):carpeta>/<path:archivo>")
    def estaticos(carpeta, archivo):
        return send_from_directory(publico / carpeta, archivo)


def pagina_de_error(codigo, mensaje):
    return render_template("error.html", codigo=codigo, mensaje=mensaje), codigo


def registrar_errores(app):
    """Todas las pantallas de error usan la plantilla común y son genéricas."""

    @app.errorhandler(CSRFError)
    def error_csrf(error):
        # El envío se rechaza igual. En el login suele ser un doble toque: el
        # primero entra y el segundo llega con el token anterior.
        if request.endpoint == "auth.login":
            if "access_token" in session:
                return redirect(url_for("clientes.lista"))
            flash("El formulario había caducado. Vuelve a intentarlo.")
            return redirect(url_for("auth.login"))
        # La búsqueda es un POST y su página puede llevar mucho rato abierta.
        if request.endpoint == "clientes.lista":
            flash("La búsqueda había caducado. Vuelve a buscar.")
            return redirect(url_for("clientes.lista"))
        # Doble toque en «Salir»: el primero ya cerró la sesión. Con la sesión
        # abierta, un token que no vale se sigue rechazando.
        if request.endpoint == "auth.logout" and "access_token" not in session:
            session.clear()  # para no repetir el aviso del primer envío
            flash("Has cerrado la sesión.")
            return redirect(url_for("auth.login"))
        return pagina_de_error(
            400, "El formulario ha caducado. Recarga la página y vuelve a enviarlo."
        )

    @app.errorhandler(HTTPException)
    def error_http(error):
        if error.code < 400:
            return error
        if error.code == 503:
            return pagina_de_error(503, error.description)
        return pagina_de_error(error.code, MENSAJES.get(error.code, MENSAJES[500]))

    @app.errorhandler(APIError)
    def error_de_datos(error):
        if error.code in ERRORES_DE_SESION:
            session.clear()
            flash("Tu sesión ha caducado. Vuelve a entrar.")
            return redirect(url_for("auth.login"))
        app.logger.error("Error de Supabase: código %s", error.code)
        return pagina_de_error(502, "No se pudo completar la operación.")

    @app.errorhandler(httpx.HTTPError)
    def error_de_conexion(error):
        app.logger.error("Error de conexión con Supabase: %s", tipo_original(error))
        return pagina_de_error(503, auth.SIN_CONEXION)


app = create_app()
