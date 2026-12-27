"""Formularios con validación en el servidor y protección CSRF."""

from flask_wtf import FlaskForm
from wtforms import PasswordField, StringField, SubmitField
from wtforms.validators import DataRequired, Email, Length

ESTADOS = ("lead", "activo", "inactivo")


def limpiar(valor):
    """Quita espacios sobrantes y caracteres nulos, que Postgres no admite."""
    return valor.replace("\x00", "").strip() if valor else ""


class LoginForm(FlaskForm):
    email = StringField(
        "Correo",
        filters=[limpiar],
        validators=[
            DataRequired("Escribe tu correo."),
            Email("El correo no es válido."),
            Length(max=254),
        ],
    )
    password = PasswordField(
        "Contraseña",
        validators=[DataRequired("Escribe tu contraseña."), Length(max=128)],
    )
    enviar = SubmitField("Entrar")
