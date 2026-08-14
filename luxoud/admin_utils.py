from django import forms
from django.db import models


class ThousandsNumberWidget(forms.TextInput):
    """Muestra el valor con puntos de miles/millones (215.000) y acepta
    que el usuario escriba con o sin ellos."""

    def format_value(self, value):
        if value in (None, ""):
            return super().format_value(value)
        try:
            n = int(value)
        except (TypeError, ValueError):
            return super().format_value(value)
        return f"{n:,}".replace(",", ".")


class ThousandsIntegerField(forms.IntegerField):
    widget = ThousandsNumberWidget

    def to_python(self, value):
        if isinstance(value, str):
            value = value.replace(".", "").replace(" ", "").strip()
        return super().to_python(value)


class ThousandsFormattedAdminMixin:
    """Aplica separador de miles/millones a todos los campos enteros del
    admin (precios, costos, stock, cantidades, montos, etc.), tanto al
    mostrarlos en el formulario como al aceptarlos de vuelta."""

    formfield_overrides = {
        models.PositiveIntegerField: {"form_class": ThousandsIntegerField},
        models.PositiveSmallIntegerField: {"form_class": ThousandsIntegerField},
        models.IntegerField: {"form_class": ThousandsIntegerField},
    }
