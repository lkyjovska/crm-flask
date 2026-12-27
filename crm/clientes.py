"""Pantallas de clientes."""

from flask import Blueprint, render_template

from crm.auth import login_required

bp = Blueprint("clientes", __name__)


@bp.get("/")
@login_required
def lista():
    return render_template("lista.html")
