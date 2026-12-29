"""Configuración de la aplicación a partir de variables de entorno."""

import os

OBLIGATORIAS = ("SUPABASE_URL", "SUPABASE_KEY", "FLASK_SECRET_KEY")
PREFIJO_PUBLISHABLE = "sb_publishable_"
# Con una clave corta se podría adivinar y falsificar la cookie de sesión.
LARGO_MINIMO_CLAVE = 32
# El formulario más grande es una nota de 2000 caracteres: unos 24 KB.
TAMANO_MAXIMO = 64 * 1024


class ErrorConfiguracion(RuntimeError):
    """Falta una variable de entorno o tiene un valor no permitido."""


def cargar_config(entorno=None):
    """Devuelve el diccionario de configuración de Flask.

    Falla al arrancar si la configuración no es válida. Los mensajes nombran
    las variables, nunca sus valores.
    """
    entorno = os.environ if entorno is None else entorno
    valores = {nombre: entorno.get(nombre, "").strip() for nombre in OBLIGATORIAS}

    faltan = [nombre for nombre, valor in valores.items() if not valor]
    if faltan:
        raise ErrorConfiguracion(
            "Faltan variables de entorno: " + ", ".join(faltan)
        )

    if not valores["SUPABASE_KEY"].startswith(PREFIJO_PUBLISHABLE):
        raise ErrorConfiguracion(
            "SUPABASE_KEY debe ser la clave publishable "
            f"(empieza por {PREFIJO_PUBLISHABLE})."
        )

    if len(valores["FLASK_SECRET_KEY"]) < LARGO_MINIMO_CLAVE:
        raise ErrorConfiguracion(
            f"FLASK_SECRET_KEY debe tener al menos {LARGO_MINIMO_CLAVE} caracteres."
        )

    # Secure solo se desactiva de forma explícita.
    cookie_segura = entorno.get("COOKIE_SECURE", "true").strip().lower()

    # Solo detrás de un proxy propio (Caddy): permite leer X-Forwarded-For.
    proxy = entorno.get("PROXY_DE_CONFIANZA", "").strip().lower()

    return {
        "PROXY_DE_CONFIANZA": proxy in ("true", "1", "si", "sí"),
        "SUPABASE_URL": valores["SUPABASE_URL"],
        "SUPABASE_KEY": valores["SUPABASE_KEY"],
        "SECRET_KEY": valores["FLASK_SECRET_KEY"],
        # Opcionales: sin ellas la ficha dice que el riesgo no está disponible.
        "RIESGO_URL": entorno.get("RIESGO_URL", "").strip(),
        "RIESGO_TOKEN": entorno.get("RIESGO_TOKEN", "").strip(),
        "SESSION_COOKIE_SECURE": cookie_segura not in ("false", "0", "no"),
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SAMESITE": "Lax",
        "MAX_CONTENT_LENGTH": TAMANO_MAXIMO,
    }
