"""Formulario de citas, con validación en el servidor y protección CSRF."""

from flask_wtf import FlaskForm
from wtforms import DateTimeLocalField, SelectField, SubmitField
from wtforms.fields import SelectChoice
from wtforms.validators import DataRequired, ValidationError

# Los mismos valores que en supabase/citas.sql, con el texto que se muestra.
MOTIVOS = {
    "vacuna": "Vacuna",
    "revision": "Revisión",
    "consulta": "Consulta",
    "cirugia": "Cirugía",
    "pregunta_precio": "Pregunta de precio",
}
ESTADOS_CITA = {
    "pendiente": "Pendiente",
    "confirmada": "Confirmada",
    "realizada": "Realizada",
    "cancelada": "Cancelada",
    "no_vino": "No vino",
}
FECHA_NO_VALIDA = "Escribe una fecha y hora válidas."


class CitaForm(FlaskForm):
    fecha_hora = DateTimeLocalField(
        "Fecha y hora",
        format=["%Y-%m-%dT%H:%M", "%Y-%m-%dT%H:%M:%S"],
        validators=[DataRequired(FECHA_NO_VALIDA)],
    )
    motivo = SelectField(
        "Motivo",
        choices=[SelectChoice(valor, texto) for valor, texto in MOTIVOS.items()],
    )
    mascota_id = SelectField("Mascota (opcional)")
    enviar = SubmitField("Añadir cita")

    def __init__(self, mascotas, **kwargs):
        # Con prefijo: en la ficha convive con el formulario de notas.
        super().__init__(prefix="cita", **kwargs)
        self.mascota_id.choices = [SelectChoice("", "Sin mascota")] + [
            SelectChoice(str(m["id"]), m["nombre"]) for m in mascotas
        ]

    def validate_fecha_hora(self, campo):
        if not 2000 <= campo.data.year <= 2100:  # un año mal tecleado
            raise ValidationError(FECHA_NO_VALIDA)

    def datos(self):
        return {
            "fecha_hora": self.fecha_hora.data.isoformat(),
            "motivo": self.motivo.data,
            "mascota_id": int(self.mascota_id.data) if self.mascota_id.data else None,
        }
