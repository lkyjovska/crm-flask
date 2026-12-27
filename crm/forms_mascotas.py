"""Formulario de mascotas, con validación en el servidor y protección CSRF."""

from flask_wtf import FlaskForm
from wtforms import SelectField, StringField, SubmitField
from wtforms.fields import SelectChoice
from wtforms.validators import DataRequired, Length

from crm.forms import limpiar

# Las mismas especies y límites que en supabase/mascotas.sql.
ESPECIES = ("perro", "gato", "ave", "conejo", "reptil", "otro")


class MascotaForm(FlaskForm):
    nombre = StringField(
        "Nombre",
        filters=[limpiar],
        validators=[
            DataRequired("El nombre es obligatorio."),
            Length(max=60, message="Máximo 60 caracteres."),
        ],
    )
    especie = SelectField("Especie", choices=[SelectChoice(e, e) for e in ESPECIES])
    raza = StringField(
        "Raza (opcional)",
        filters=[limpiar],
        validators=[Length(max=60, message="Máximo 60 caracteres.")],
    )
    enviar = SubmitField("Guardar")

    def datos(self):
        return {
            "nombre": self.nombre.data,
            "especie": self.especie.data,
            "raza": self.raza.data or None,
        }
