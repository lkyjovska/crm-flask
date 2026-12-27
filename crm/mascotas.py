"""Alta, edición y baja de las mascotas de un cliente."""

from flask import (
    Blueprint,
    abort,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)
from postgrest.exceptions import APIError

from crm.auth import login_required
from crm.clientes import obtener_cliente
from crm.db import db
from crm.forms_mascotas import MascotaForm

bp = Blueprint("mascotas", __name__, url_prefix="/clientes/<uuid:cliente_id>/mascotas")


def obtener_mascota(cliente_id, mascota_id):
    """Solo si es de ese cliente; si no, 404."""
    filas = (
        db().table("mascotas").select("*").eq("id", mascota_id)
        .eq("cliente_id", str(cliente_id)).limit(1).execute().data
    )
    if not filas:
        abort(404)
    return filas[0]


def a_la_ficha(cliente_id, mensaje):
    flash(mensaje)
    return redirect(url_for("clientes.ficha", cliente_id=cliente_id))


@bp.route("/nueva", methods=["GET", "POST"])
@login_required
def alta(cliente_id):
    cliente = obtener_cliente(cliente_id)
    form = MascotaForm()
    if form.validate_on_submit():
        datos = {"cliente_id": str(cliente_id), **form.datos()}
        try:
            db().table("mascotas").insert(datos).execute()
        except APIError as error:
            if error.code != "23503":  # el cliente se acaba de dar de baja
                raise
            abort(404)
        return a_la_ficha(cliente_id, "Mascota añadida.")
    return render_template(
        "formulario_mascota.html", form=form, cliente=cliente, titulo="Nueva mascota"
    )


@bp.route("/<int:mascota_id>/editar", methods=["GET", "POST"])
@login_required
def edicion(cliente_id, mascota_id):
    cliente = obtener_cliente(cliente_id)
    form = MascotaForm(data=obtener_mascota(cliente_id, mascota_id))
    if form.validate_on_submit():
        filas = (
            db().table("mascotas").update(form.datos()).eq("id", mascota_id)
            .eq("cliente_id", str(cliente_id)).execute().data
        )
        if not filas:
            abort(404)
        return a_la_ficha(cliente_id, "Cambios guardados.")
    return render_template(
        "formulario_mascota.html", form=form, cliente=cliente, titulo="Editar mascota"
    )


@bp.route("/<int:mascota_id>/quitar", methods=["GET", "POST"])
@login_required
def baja(cliente_id, mascota_id):
    if request.method == "GET":
        return render_template(
            "quitar_mascota.html",
            cliente=obtener_cliente(cliente_id),
            mascota=obtener_mascota(cliente_id, mascota_id),
        )
    filas = (
        db().table("mascotas").delete().eq("id", mascota_id)
        .eq("cliente_id", str(cliente_id)).execute().data
    )
    if not filas:
        abort(404)
    return a_la_ficha(cliente_id, "Mascota quitada.")
