"""La hora de la clínica. Las citas se guardan así, sin zona horaria."""

from datetime import datetime
from zoneinfo import ZoneInfo

ESPANA = ZoneInfo("Europe/Madrid")


def ahora_en_espana():
    """Sin zona, para compararla con `citas.fecha_hora`."""
    return datetime.now(ESPANA).replace(tzinfo=None)


def ha_pasado(fecha_hora):
    return datetime.fromisoformat(fecha_hora) <= ahora_en_espana()
