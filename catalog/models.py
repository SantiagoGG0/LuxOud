from django.db import models
from django.urls import reverse
from django.utils.text import slugify
from simple_history.models import HistoricalRecords

GENDER_CHOICES = [
    ("masculino", "Masculino"),
    ("femenino", "Femenino"),
    ("unisex", "Unisex"),
]

# Formas de ícono disponibles para una familia olfativa (ver note_icon.html).
# El nombre/etiqueta de la familia sí es libre y se puede añadir desde el
# admin; el ícono se elige de estas 8 formas ya dibujadas.
ICON_CHOICES = [
    ("citrus", "Cítrico (sol)"),
    ("floral", "Floral (pétalos)"),
    ("spice", "Especiado (rombo)"),
    ("woody", "Amaderado (árbol)"),
    ("amber", "Ámbar (hexágono)"),
    ("musk", "Almizclado (ondas)"),
    ("sweet", "Dulce (gota)"),
    ("fresh", "Fresco (círculos)"),
]

AVAILABLE_SIZE_CHOICES = [30, 50, 100]

CONCENTRATION_CHOICES = [
    ("extrait", "Extrait de Parfum"),
    ("edp", "Eau de Parfum"),
    ("edt", "Eau de Toilette"),
    ("edc", "Eau de Cologne"),
    ("eau_fraiche", "Eau Fraiche"),
]

MOMENT_CHOICES = [
    ("dia", "Día"),
    ("noche", "Noche"),
]

CLIMATE_CHOICES = [
    ("calido", "Cálido"),
    ("frio", "Frío"),
]

OCCASION_CHOICES = [
    ("diario", "Diario"),
    ("cita", "Cita"),
    ("evento", "Evento"),
]


class ScentFamily(models.Model):
    """Familia olfativa (ej. Cítrico, Floral...). Administrable: se pueden
    añadir nuevas familias además de las iniciales, eligiendo cuál de los
    8 íconos dibujados usar para representarla y qué color de acento tiene."""

    name = models.CharField("nombre", max_length=60, unique=True)
    icon_key = models.CharField("ícono", max_length=10, choices=ICON_CHOICES, default="fresh")
    blurb = models.CharField("descripción corta", max_length=140, blank=True, help_text="Se muestra en la rueda de familias olfativas del inicio.")
    order = models.PositiveIntegerField("orden", default=0)
    color = models.CharField("color", max_length=7, default="#C6A15B", help_text="Color de acento de la familia (barras, íconos). Se elige a mano.")
    intensity = models.PositiveSmallIntegerField("intensidad (1-5)", default=3)

    class Meta:
        verbose_name = "familia olfativa"
        verbose_name_plural = "Familias olfativas"
        ordering = ["order", "name"]

    def __str__(self):
        return self.name


class Brand(models.Model):
    name = models.CharField("nombre", max_length=80, unique=True)
    slug = models.SlugField(max_length=90, unique=True, blank=True)
    banner_image = models.ImageField("foto ambientada", upload_to="brands/", blank=True, null=True)
    order = models.PositiveIntegerField("orden", default=0)

    history = HistoricalRecords()

    class Meta:
        verbose_name = "marca"
        verbose_name_plural = "Marcas"
        ordering = ["order", "name"]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    def product_count(self):
        return self.products.count()


class Note(models.Model):
    name = models.CharField("nombre", max_length=60, unique=True)
    category = models.ForeignKey(ScentFamily, verbose_name="familia olfativa", related_name="notes", on_delete=models.PROTECT)

    class Meta:
        verbose_name = "nota olfativa"
        verbose_name_plural = "Notas olfativas"
        ordering = ["category__order", "name"]

    def __str__(self):
        return f"{self.name} ({self.category.name})"


class Product(models.Model):
    brand = models.ForeignKey(Brand, verbose_name="marca", related_name="products", on_delete=models.PROTECT)
    name = models.CharField("nombre", max_length=120)
    slug = models.SlugField(max_length=140, unique=True, blank=True)
    gender = models.CharField("género", max_length=10, choices=GENDER_CHOICES)
    stock = models.PositiveIntegerField(
        "stock", default=0,
        help_text="Se calcula automáticamente a partir de las existencias por bodega (ver Bodegas → Existencias).",
    )
    is_bestseller = models.BooleanField("más vendido", default=False)
    is_new = models.BooleanField("nuevo", default=False)
    rating = models.DecimalField("calificación", max_digits=2, decimal_places=1, default=0)
    description = models.TextField("descripción", blank=True)

    country = models.CharField("país", max_length=60, blank=True)
    concentration = models.CharField("concentración", max_length=20, choices=CONCENTRATION_CHOICES, blank=True)
    volume_ml = models.PositiveIntegerField("ml (contenido de referencia)", null=True, blank=True)
    longevity = models.CharField("duración aproximada", max_length=60, blank=True, help_text="Ej: 6-8 horas")
    release_year = models.PositiveIntegerField("año", null=True, blank=True)
    profile = models.CharField("perfil", max_length=150, blank=True, help_text="Ej: Amaderado especiado")

    projection = models.PositiveSmallIntegerField(
        "proyección (0-100)", default=60,
        help_text="Qué tanto se percibe la fragancia a distancia. Guía: Media 50-65, Alta 70-85, Muy alta 86-100.",
    )
    moment = models.CharField("momento", max_length=10, choices=MOMENT_CHOICES, blank=True)
    climate = models.CharField("clima", max_length=10, choices=CLIMATE_CHOICES, blank=True)
    occasion = models.CharField("ocasión", max_length=10, choices=OCCASION_CHOICES, blank=True)

    notes_top = models.ManyToManyField(Note, verbose_name="notas de salida", related_name="as_top", blank=True)
    notes_heart = models.ManyToManyField(Note, verbose_name="notas de corazón", related_name="as_heart", blank=True)
    notes_base = models.ManyToManyField(Note, verbose_name="notas de fondo", related_name="as_base", blank=True)

    main_image = models.ImageField("foto principal", upload_to="products/", blank=True, null=True)
    alt_image_1 = models.ImageField("foto — ángulo 2", upload_to="products/", blank=True, null=True)
    alt_image_2 = models.ImageField("foto — ángulo 3", upload_to="products/", blank=True, null=True)

    created_at = models.DateTimeField("creado", auto_now_add=True)
    updated_at = models.DateTimeField("actualizado", auto_now=True)

    history = HistoricalRecords()

    class Meta:
        verbose_name = "fragancia"
        verbose_name_plural = "Fragancias"
        ordering = ["brand__name", "name"]

    def __str__(self):
        return f"{self.brand.name} — {self.name}"

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(f"{self.brand.name}-{self.name}")
            slug = base
            n = 1
            while Product.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                n += 1
                slug = f"{base}-{n}"
            self.slug = slug
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse("catalog:product_detail", args=[self.slug])

    @property
    def tag(self):
        if self.is_bestseller:
            return "bestseller"
        if self.is_new:
            return "new"
        return "none"

    @property
    def stock_tone(self):
        if self.stock == 0:
            return "out"
        if self.stock <= 4:
            return "low"
        return "ok"

    @property
    def available_sizes(self):
        return [sp.size for sp in self.size_prices.all()]

    @property
    def min_size(self):
        sizes = self.available_sizes
        return sizes[0] if sizes else 0

    @property
    def price_from(self):
        return self.get_price(self.min_size)

    def get_price(self, size):
        for sp in self.size_prices.all():
            if sp.size == int(size):
                return sp.sale_price
        return 0

    @property
    def sizes(self):
        """Precios de venta por tamaño, ej. {"50": 150000, "100": 215000} —
        usado por la ficha de producto pública (ver product_detail.html /
        static/js/app.js) para actualizar el precio mostrado al cambiar de
        tamaño. Nunca incluye el precio de compra."""
        return {str(sp.size): sp.sale_price for sp in self.size_prices.all()}

    @property
    def reviews_count(self):
        return self.reviews.count()

    @property
    def rating_avg(self):
        agg = self.reviews.aggregate(models.Avg("rating"))["rating__avg"]
        return round(agg, 1) if agg else self.rating

    @property
    def rating_rounded(self):
        return int(round(float(self.rating_avg)))

    @property
    def projection_label(self):
        if self.projection >= 86:
            return "Muy alta"
        if self.projection >= 70:
            return "Alta"
        if self.projection >= 50:
            return "Media"
        return "Baja"

    @property
    def accord(self):
        return [pa.family for pa in self.accords.all()]


class ProductAccord(models.Model):
    """Una de hasta 4 familias olfativas que componen el 'acorde' de una
    fragancia, en el orden elegido desde el admin. Alimenta el gráfico de
    reparto y la etiqueta de familia de las tarjetas — el reparto siempre es
    igual entre las familias usadas (100 / cantidad de familias)."""

    product = models.ForeignKey(Product, verbose_name="fragancia", related_name="accords", on_delete=models.CASCADE)
    family = models.ForeignKey(ScentFamily, verbose_name="familia olfativa", related_name="+", on_delete=models.PROTECT)
    order = models.PositiveSmallIntegerField("orden", default=0, help_text="Orden en que se muestra la familia.")

    class Meta:
        verbose_name = "acorde"
        verbose_name_plural = "Acordes"
        ordering = ["order"]
        unique_together = ("product", "order")

    def __str__(self):
        return f"{self.product} — {self.family.name} (#{self.order})"


class ProductSize(models.Model):
    """Precio de compra y de venta de una fragancia para un tamaño (ml)
    específico. Cada tamaño se administra por separado — el precio de venta
    es el que ve el cliente; el de compra es de referencia interna y nunca
    se expone en la tienda pública."""

    product = models.ForeignKey(Product, verbose_name="fragancia", related_name="size_prices", on_delete=models.CASCADE)
    size = models.PositiveIntegerField("tamaño (ml)")
    purchase_price = models.PositiveIntegerField("precio de compra (COP)", default=0)
    sale_price = models.PositiveIntegerField("precio de venta (COP)")

    class Meta:
        verbose_name = "tamaño y precio"
        verbose_name_plural = "Tamaños y precios"
        ordering = ["size"]
        unique_together = ("product", "size")

    def __str__(self):
        return f"{self.product} — {self.size}ml"

    @property
    def margin(self):
        return self.sale_price - self.purchase_price


class Review(models.Model):
    product = models.ForeignKey(Product, verbose_name="fragancia", related_name="reviews", on_delete=models.CASCADE)
    name = models.CharField("nombre del cliente", max_length=80)
    rating = models.PositiveSmallIntegerField("calificación", default=5)
    comment = models.TextField("comentario")
    created_at = models.DateTimeField("fecha", auto_now_add=True)

    class Meta:
        verbose_name = "reseña"
        verbose_name_plural = "Reseñas"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.name} — {self.product.name} ({self.rating}★)"
