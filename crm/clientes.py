"""Pantallas de clientes."""

from flask import Blueprint, render_template, request

from crm.auth import login_required
from crm.db import db
from crm.forms import ESTADOS, limpiar

bp = Blueprint("clientes", __name__)

POR_PAGINA = 20
CAMPOS_BUSQUEDA = ("nombre", "email", "telefono", "empresa")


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


@bp.get("/")
@login_required
def lista():
    texto = limpiar(request.args.get("q"))[:100]
    estado = request.args.get("estado", "")
    if estado not in ESTADOS:
        estado = ""
    pagina = min(max(request.args.get("pagina", 1, type=int), 1), 10_000)

    consulta = db().table("clientes").select("*")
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
    )
