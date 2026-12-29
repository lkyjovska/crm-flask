"""Alta de citas y cambios de estado. Las citas no se borran."""

from flask import Blueprint, abort, flash, redirect, request, url_for
from postgrest.exceptions import APIError

from crm.auth import login_required
from crm.clientes import obtener_cliente, obtener_mascotas, pintar_ficha
from crm.db import db
from crm.forms_citas import CitaForm
from crm.horario import ahora_en_espana, ha_pasado

bp = Blueprint("citas", __name__, url_prefix="/clientes/<uuid:cliente_id>/citas")

ABIERTAS = ("pendiente", "confirmada")
# Estado nuevo -> estados desde los que se puede llegar. `pendiente` es Deshacer.
DESDE = {
    "confirmada": ("pendiente",),
    "realizada": ABIERTAS,
    "cancelada": ABIERTAS,
    "no_vino": ABIERTAS,
    "pendiente": ("realizada", "cancelada", "no_vino"),
}
# Solo se sabe si vino cuando ya ha pasado la fecha.
SOLO_PASADAS = ("realizada", "no_vino")
# Un número mayor no cabe en la columna `id` (bigint): así da 404 y no un error.
CITA_ID = "<int(max=9223372036854775807):cita_id>"
# Paso del recordatorio -> (columna que se marca, lo que debe cumplirse antes).
PASOS = {
    "enviado": ("recordatorio_enviado", {"recordatorio_enviado": False}),
    "contesto": ("contesto", {"recordatorio_enviado": True, "contesto": False}),
}


def a_la_ficha(cliente_id, mensaje):
    flash(mensaje)
    return redirect(url_for("clientes.ficha", cliente_id=cliente_id))


def cambiar(
    cliente_id, cita_id, cambios, estados, condiciones, mensaje, solo_pasada=False
):
    """Aplica el cambio solo si la cita sigue como la vio quien pulsó."""
    consulta = (
        db().table("citas").update(cambios).eq("id", cita_id)
        .eq("cliente_id", str(cliente_id)).in_("estado", list(estados))
    )
    for columna, valor in condiciones.items():
        consulta = consulta.eq(columna, valor)
    if solo_pasada:
        consulta = consulta.lte("fecha_hora", ahora_en_espana().isoformat())
    if consulta.execute().data:
        return a_la_ficha(cliente_id, mensaje)

    filas = (
        db().table("citas").select("estado, fecha_hora").eq("id", cita_id)
        .eq("cliente_id", str(cliente_id)).limit(1).execute().data
    )
    if not filas:
        abort(404)
    cita = filas[0]
    if solo_pasada and cita["estado"] in estados and not ha_pasado(cita["fecha_hora"]):
        return a_la_ficha(cliente_id, "Esa cita todavía no ha llegado.")
    # Doble toque, o alguien la cambió desde otra pantalla.
    return a_la_ficha(cliente_id, "Esa cita ya había cambiado. Revisa cómo está.")


@bp.post("")
@login_required
def alta(cliente_id):
    cliente = obtener_cliente(cliente_id)
    form = CitaForm(obtener_mascotas(cliente_id))
    if not form.validate_on_submit():
        return pintar_ficha(cliente, cita_form=form)
    try:
        db().table("citas").insert(
            {"cliente_id": str(cliente_id), **form.datos()}
        ).execute()
    except APIError as error:
        if error.code != "23503":  # el cliente o la mascota se acaban de quitar
            raise
        abort(404)
    return a_la_ficha(cliente_id, "Cita añadida.")


@bp.post(f"/{CITA_ID}/estado")
@login_required
def estado(cliente_id, cita_id):
    nuevo = request.form.get("estado")
    if nuevo not in DESDE:
        abort(400)
    return cambiar(
        cliente_id, cita_id, {"estado": nuevo}, DESDE[nuevo], {}, "Cita actualizada.",
        solo_pasada=nuevo in SOLO_PASADAS,
    )


@bp.post(f"/{CITA_ID}/recordatorio")
@login_required
def recordatorio(cliente_id, cita_id):
    paso = request.form.get("paso")
    if paso not in PASOS:
        abort(400)
    columna, condiciones = PASOS[paso]
    return cambiar(
        cliente_id, cita_id, {columna: True}, ABIERTAS, condiciones,
        "Recordatorio anotado.",
    )
