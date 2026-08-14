from django.db import models
from simple_history.models import HistoricalRecords


class Order(models.Model):
    STATUS_PENDING = "pendiente"
    STATUS_SENT = "enviado_whatsapp"
    STATUS_CONFIRMED = "confirmado"
    STATUS_CANCELLED = "cancelado"
    STATUS_CHOICES = [
        (STATUS_PENDING, "Pendiente"),
        (STATUS_SENT, "Enviado por WhatsApp"),
        (STATUS_CONFIRMED, "Confirmado"),
        (STATUS_CANCELLED, "Cancelado"),
    ]

    status = models.CharField("estado", max_length=20, choices=STATUS_CHOICES, default=STATUS_SENT)
    session_key = models.CharField("sesión del cliente", max_length=40, blank=True)
    total = models.PositiveIntegerField("total (COP)", default=0)
    created_at = models.DateTimeField("creado", auto_now_add=True)
    updated_at = models.DateTimeField("actualizado", auto_now=True)

    history = HistoricalRecords()

    class Meta:
        verbose_name = "pedido"
        verbose_name_plural = "Pedidos"
        ordering = ["-created_at"]

    def __str__(self):
        return f"Pedido #{self.pk} — {self.get_status_display()}"


class OrderItem(models.Model):
    order = models.ForeignKey(Order, verbose_name="pedido", related_name="items", on_delete=models.CASCADE)
    product = models.ForeignKey("catalog.Product", verbose_name="fragancia", null=True, on_delete=models.SET_NULL)

    # Snapshot fields: preserve what the customer actually ordered even if the
    # product is later edited/removed from the catalog.
    brand_name = models.CharField("marca", max_length=80)
    product_name = models.CharField("fragancia", max_length=120)
    size = models.PositiveSmallIntegerField("tamaño (ml)")
    qty = models.PositiveSmallIntegerField("cantidad")
    unit_price = models.PositiveIntegerField("precio unitario (COP)")

    class Meta:
        verbose_name = "artículo del pedido"
        verbose_name_plural = "Artículos del pedido"

    def __str__(self):
        return f"{self.brand_name} — {self.product_name} ({self.size}ml) x{self.qty}"

    @property
    def line_total(self):
        return self.unit_price * self.qty
