"""Formularios de clientes, con validación en el servidor y protección CSRF."""

from flask_wtf import FlaskForm
from wtforms import SelectField, StringField, SubmitField, TextAreaField
from wtforms.fields import SelectChoice
from wtforms.validators import DataRequired, Email, Length, Optional

from crm.forms import ESTADOS, limpiar


def limpiar_email(valor):
    """En minúsculas, para que `Ana@` y `ana@` sean el mismo correo."""
    return limpiar(valor).lower()


def limpiar_texto(valor):
    """Los saltos del navegador son `\\r\\n`; se guardan y cuentan como `\\n`."""
    return limpiar(valor).replace("\r\n", "\n")


class NotaForm(FlaskForm):
    texto = TextAreaField(
        "Nueva nota",
        filters=[limpiar_texto],
        validators=[
            DataRequired("Escribe el texto de la nota."),
            Length(max=2000, message="Máximo 2000 caracteres."),
        ],
    )
    enviar = SubmitField("Añadir nota")


class ClienteForm(FlaskForm):
    # Los límites son los mismos que en supabase/schema.sql.
    nombre = StringField(
        "Nombre",
        filters=[limpiar],
        validators=[
            DataRequired("El nombre es obligatorio."),
            Length(max=100, message="Máximo 100 caracteres."),
        ],
    )
    email = StringField(
        "Correo (opcional)",
        filters=[limpiar_email],
        validators=[
            Optional(),
            Email("El correo no es válido."),
            Length(max=254, message="Máximo 254 caracteres."),
        ],
    )
    telefono = StringField(
        "Teléfono (opcional)",
        filters=[limpiar],
        validators=[Length(max=30, message="Máximo 30 caracteres.")],
    )
    empresa = StringField(
        "Empresa (opcional)",
        filters=[limpiar],
        validators=[Length(max=100, message="Máximo 100 caracteres.")],
    )
    estado = SelectField("Estado", choices=[SelectChoice(e, e) for e in ESTADOS])
    enviar = SubmitField("Guardar")

    def datos(self):
        """Columnas a guardar; los campos opcionales vacíos van como null."""
        return {
            "nombre": self.nombre.data,
            "email": self.email.data or None,
            "telefono": self.telefono.data or None,
            "empresa": self.empresa.data or None,
            "estado": self.estado.data,
        }
