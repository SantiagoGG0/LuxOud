from urllib.parse import quote

from django.db import models
from simple_history.models import HistoricalRecords


class SiteSettings(models.Model):
    """Singleton: configuración global editable desde el panel de Django."""

    whatsapp_number = models.CharField("número de WhatsApp", max_length=20, default="573205534861")
    instagram_handle = models.CharField("usuario de Instagram", max_length=60, default="luxoudoficial")
    show_trust_strip = models.BooleanField("mostrar franja de confianza", default=True)
    banner_text = models.CharField(
        "texto del banner superior", max_length=160, blank=True,
        help_text="Franja simple e informativa arriba de todo el sitio. Vacío = oculto.",
    )

    hero_video = models.FileField("video de fondo (hero)", upload_to="site/", blank=True, null=True)
    hero_background_image = models.ImageField("foto de fondo (hero)", upload_to="site/", blank=True, null=True)
    banner_hombre = models.ImageField("banner — Hombre", upload_to="site/", blank=True, null=True)
    banner_mujer = models.ImageField("banner — Mujer", upload_to="site/", blank=True, null=True)
    banner_unisex = models.ImageField("banner — Unisex", upload_to="site/", blank=True, null=True)
    contact_atmosphere_image = models.ImageField("foto ambientada — contacto", upload_to="site/", blank=True, null=True)

    updated_at = models.DateTimeField("última actualización", auto_now=True)

    history = HistoricalRecords()

    class Meta:
        verbose_name = "configuración del sitio"
        verbose_name_plural = "Configuración del sitio"

    def __str__(self):
        return "Configuración del sitio"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        pass

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    @property
    def whatsapp_digits(self):
        return "".join(ch for ch in self.whatsapp_number if ch.isdigit())

    @property
    def whatsapp_link(self):
        message = "Hola LUX OUD, quiero más información sobre sus perfumes."
        return f"https://wa.me/{self.whatsapp_digits}?text={quote(message)}"


class HeroCarouselItem(models.Model):
    """Frasco del carrusel del hero (inicio). Sube la foto ya recortada, con
    fondo transparente — una foto con fondo blanco u otros elementos rompe el
    efecto de la franja gigante de texto detrás del frasco."""

    label = models.CharField("nombre a mostrar", max_length=120, help_text="Ej: Bharara — Rome Pour Homme")
    image = models.ImageField("foto del frasco (fondo transparente)", upload_to="hero/")
    bg_color = models.CharField("color de fondo", max_length=7, default="#0d0d0d", help_text="Hex, ej: #0d0d0d")
    glow_color = models.CharField("color del resplandor", max_length=7, default="#3a2a1a", help_text="Hex, ej: #3a2a1a")
    product = models.ForeignKey(
        "catalog.Product", verbose_name="fragancia (opcional)", related_name="+",
        null=True, blank=True, on_delete=models.SET_NULL,
        help_text="Si se elige, el frasco enlaza a su ficha de producto.",
    )
    order = models.PositiveIntegerField("orden", default=0)

    class Meta:
        verbose_name = "frasco del carrusel (inicio)"
        verbose_name_plural = "Carrusel del inicio"
        ordering = ["order", "id"]

    def __str__(self):
        return self.label
