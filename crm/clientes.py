"""Pantallas de clientes y sus notas."""

from datetime import datetime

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
from crm.db import db
from crm.forms import ESTADOS, limpiar
from crm.forms_citas import ESTADOS_CITA, MOTIVOS, CitaForm
from crm.forms_clientes import ClienteForm, NotaForm
from crm.horario import ha_pasado
from crm.riesgo import riesgo_de_abandono

bp = Blueprint("clientes", __name__)

POR_PAGINA = 20
# `nombres_mascotas` es un campo calculado definido en supabase/mascotas.sql.
CAMPOS_BUSQUEDA = ("nombre", "email", "telefono", "empresa", "nombres_mascotas")


def filtro_de_busqueda(texto):
    """Filtro `or` de PostgREST que busca `texto` de forma literal.

    Primero se escapan los comodines de LIKE y después las comillas, para que
    comas, puntos o paréntesis no puedan añadir condiciones al filtro.
    PostgREST convierte `*` en `%` y no permite escaparlo: se usa `_`.
    """
    patron = texto.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    patron = patron.replace("*", "_")
    valor = patron.replace("\\", "\\\\").replace('"', '\\"')
    return ",".join(f'{campo}.ilike."%{valor}%"' for campo in CAMPOS_BUSQUEDA)


def contar(tabla, **iguales):
    """Total de filas, calculado por la base de datos sin traerlas todas."""
    consulta = db().table(tabla).select("id", count="exact")
    for columna, valor in iguales.items():
        consulta = consulta.eq(columna, valor)
    return consulta.limit(1).execute().count or 0


def resumen():
    return {
        "Clientes": contar("clientes"),
        "Activos": contar("clientes", estado="activo"),
        "Leads": contar("clientes", estado="lead"),
        "Mascotas": contar("mascotas"),
        "Notas": contar("notas"),
    }


@bp.route("/", methods=["GET", "POST"])
@login_required
def lista():
    # Lo buscado viaja en el cuerpo del POST, nunca en la dirección, que queda
    # en el historial y en los registros del servidor.
    if request.method == "GET" and request.args:
        return redirect(url_for("clientes.lista"))

    texto = limpiar(request.form.get("q"))[:100]
    estado = request.form.get("estado", "")
    if estado not in ESTADOS:
        estado = ""
    pagina = min(max(request.form.get("pagina", 1, type=int), 1), 10_000)

    consulta = db().table("clientes").select("*, mascotas(nombre)")
    if texto:
        consulta = consulta.or_(filtro_de_busqueda(texto))
    if estado:
        consulta = consulta.eq("estado", estado)

    # Se pide una fila de más para saber si hay página siguiente.
    inicio = (pagina - 1) * POR_PAGINA
    filas = (
        consulta.order("creado_en", desc=True)
        .order("nombre")
        .range(inicio, inicio + POR_PAGINA)
        .execute()
        .data
    )

    return render_template(
        "lista.html",
        clientes=filas[:POR_PAGINA],
        hay_siguiente=len(filas) > POR_PAGINA,
        pagina=pagina,
        q=texto,
        estado=estado,
        estados=ESTADOS,
        resumen=resumen(),
    )


CORREO_REPETIDO = "Ya existe un cliente con ese correo."


def obtener_cliente(cliente_id):
    filas = (
        db().table("clientes").select("*").eq("id", str(cliente_id)).limit(1)
        .execute().data
    )
    if not filas:
        abort(404)
    return filas[0]


def guardar(form, consulta):
    """Ejecuta el alta o la edición. Devuelve None si el correo ya existe."""
    try:
        return consulta.execute().data
    except APIError as error:
        if error.code != "23505":  # unique_violation
            raise
        form.email.errors.append(CORREO_REPETIDO)
        return None


@bp.app_template_filter("fecha")
def fecha(valor):
    """De la marca ISO de Supabase a dd/mm/aaaa (en UTC)."""
    return datetime.fromisoformat(valor).strftime("%d/%m/%Y")


@bp.app_template_filter("fecha_hora")
def fecha_hora(valor):
    """De la fecha de una cita (hora de la clínica) a dd/mm/aaaa hh:mm."""
    return datetime.fromisoformat(valor).strftime("%d/%m/%Y %H:%M")


def obtener_mascotas(cliente_id):
    return (
        db().table("mascotas").select("*").eq("cliente_id", str(cliente_id))
        .order("nombre").execute().data
    )


def pintar_ficha(cliente, nota_form=None, cita_form=None):
    """La ficha completa. Recibe el formulario que se haya enviado con errores."""
    cliente_id = cliente["id"]
    con_errores = any(f is not None and f.errors for f in (nota_form, cita_form))
    notas = (
        db().table("notas").select("*").eq("cliente_id", cliente_id)
        .order("creado_en", desc=True).order("id", desc=True)
        .execute().data
    )
    mascotas = obtener_mascotas(cliente_id)
    citas = (
        db().table("citas").select("*").eq("cliente_id", cliente_id)
        .order("fecha_hora", desc=True).order("id", desc=True)
        .execute().data
    )
    # Vista definida en supabase/citas.sql.
    resumen_citas = (
        db().table("resumen_citas").select("*").eq("cliente_id", cliente_id)
        .limit(1).execute().data
    )
    resumen_citas = resumen_citas[0] if resumen_citas else None
    return render_template(
        "detalle.html",
        # Al repintar con errores no se consulta la API ni sale el recuadro.
        riesgo=None
        if con_errores
        else riesgo_de_abandono(resumen_citas, len(mascotas), len(notas)),
        cliente=cliente,
        mascotas=mascotas,
        notas=notas,
        citas=citas,
        resumen_citas=resumen_citas,
        nombres={m["id"]: m["nombre"] for m in mascotas},
        motivos=MOTIVOS,
        estados_cita=ESTADOS_CITA,
        ha_pasado=ha_pasado,
        form=nota_form or NotaForm(formdata=None),
        cita_form=cita_form or CitaForm(mascotas, formdata=None),
    )


@bp.route("/clientes/<uuid:cliente_id>", methods=["GET", "POST"])
@login_required
def ficha(cliente_id):
    cliente = obtener_cliente(cliente_id)
    form = NotaForm()
    if form.validate_on_submit():
        nota = {"cliente_id": str(cliente_id), "texto": form.texto.data}
        try:
            db().table("notas").insert(nota).execute()
        except APIError as error:
            if error.code != "23503":  # el cliente se acaba de dar de baja
                raise
            abort(404)
        flash("Nota añadida.")
        return redirect(url_for("clientes.ficha", cliente_id=cliente_id))

    return pintar_ficha(cliente, nota_form=form)


@bp.route("/clientes/nuevo", methods=["GET", "POST"])
@login_required
def alta():
    form = ClienteForm()
    if (
        form.validate_on_submit()
        and guardar(form, db().table("clientes").insert(form.datos())) is not None
    ):
        flash("Cliente creado.")
        return redirect(url_for("clientes.lista"))
    return render_template("formulario.html", form=form, titulo="Nuevo cliente")


@bp.route("/clientes/<uuid:cliente_id>/editar", methods=["GET", "POST"])
@login_required
def edicion(cliente_id):
    cliente = obtener_cliente(cliente_id)
    form = ClienteForm(data=cliente)
    if form.validate_on_submit():
        consulta = (
            db().table("clientes").update(form.datos()).eq("id", str(cliente_id))
        )
        filas = guardar(form, consulta)
        if filas is not None:
            if not filas:  # se dio de baja mientras se editaba
                abort(404)
            flash("Cambios guardados.")
            return redirect(url_for("clientes.lista"))
    return render_template("formulario.html", form=form, titulo="Editar cliente")


@bp.route("/clientes/<uuid:cliente_id>/baja", methods=["GET", "POST"])
@login_required
def baja(cliente_id):
    if request.method == "GET":
        return render_template(
            "confirmar_baja.html", cliente=obtener_cliente(cliente_id)
        )
    if not db().table("clientes").delete().eq("id", str(cliente_id)).execute().data:
        abort(404)
    flash("Cliente dado de baja.")
    return redirect(url_for("clientes.lista"))
