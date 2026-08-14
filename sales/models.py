from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.utils import timezone
from simple_history.models import HistoricalRecords

from catalog.models import Product
from warehouses.models import Stock, Warehouse
from warehouses.services import adjust_stock

CHANNEL_CHOICES = [
    ("instagram", "Instagram"),
    ("feria", "Feria / evento"),
    ("tienda_fisica", "Tienda física"),
    ("referido", "Referido"),
    ("otro", "Otro"),
]

PAYMENT_CONTADO = "contado"
PAYMENT_CONTADO_1D = "contado_1d"
PAYMENT_CREDITO = "credito"
PAYMENT_CHOICES = [
    (PAYMENT_CONTADO, "Contado"),
    (PAYMENT_CONTADO_1D, "Contado a 1 día"),
    (PAYMENT_CREDITO, "Crédito"),
]


class Sale(models.Model):
    """Venta manual registrada por un canal distinto a la tienda web (la
    tienda web genera sus propios `orders.Order`). Al guardarse, descuenta
    `quantity` del stock del producto; si se edita o elimina, el stock se
    ajusta para mantener la trazabilidad correcta del inventario.

    Si `payment_type` es crédito, `receivables` escucha la señal de guardado
    y crea/actualiza automáticamente la Cuenta de cobro correspondiente.
    """

    product = models.ForeignKey(Product, verbose_name="fragancia", related_name="sales", on_delete=models.PROTECT)
    warehouse = models.ForeignKey(Warehouse, verbose_name="bodega", related_name="sales", on_delete=models.PROTECT)
    size = models.PositiveIntegerField("tamaño (ml)")
    quantity = models.PositiveIntegerField("cantidad vendida", default=1)
    unit_price = models.PositiveIntegerField("precio unitario (COP)")

    channel = models.CharField("canal", max_length=20, choices=CHANNEL_CHOICES, default="otro")
    customer_name = models.CharField("cliente", max_length=120, blank=True)
    customer_phone = models.CharField("teléfono del cliente", max_length=30, blank=True)

    sale_date = models.DateField("fecha de venta", default=timezone.localdate)
    payment_type = models.CharField(
        "forma de pago", max_length=10, choices=PAYMENT_CHOICES, default=PAYMENT_CONTADO,
        help_text="Crédito: se administra después en Cuentas de cobro (ahí se decide si se paga de una vez o en varias cuotas).",
    )
    notes = models.TextField("notas", blank=True)

    created_at = models.DateTimeField("registrado", auto_now_add=True)
    updated_at = models.DateTimeField("actualizado", auto_now=True)

    history = HistoricalRecords()

    class Meta:
        verbose_name = "venta"
        verbose_name_plural = "Ventas"
        ordering = ["-sale_date", "-created_at"]

    def __str__(self):
        return f"Venta #{self.pk} — {self.product} x{self.quantity}"

    @property
    def total(self):
        return self.quantity * self.unit_price

    def _previous_state(self):
        return Sale.objects.filter(pk=self.pk).first() if self.pk else None

    def clean(self):
        super().clean()
        if self.product_id and self.warehouse_id and self.size:
            previous = self._previous_state()
            same_cell = previous is not None and (previous.warehouse_id, previous.product_id, previous.size) == (self.warehouse_id, self.product_id, self.size)
            if not same_cell and self.size not in self.product.available_sizes:
                raise ValidationError({"size": "Este tamaño no está definido para esta fragancia. Defínelo primero en Fragancias → Tamaños y precios."})
            already_deducted = previous.quantity if same_cell else 0
            current_qty = Stock.objects.filter(
                warehouse_id=self.warehouse_id, product_id=self.product_id, size=self.size,
            ).values_list("quantity", flat=True).first() or 0
            available = current_qty + already_deducted
            if self.quantity > available:
                raise ValidationError({"quantity": f"Stock insuficiente en esta bodega. Disponible: {available} unidades."})

    def save(self, *args, **kwargs):
        previous = self._previous_state()
        super().save(*args, **kwargs)

        if previous is None:
            adjust_stock(self.warehouse_id, self.product_id, self.size, -self.quantity)
        else:
            cell_changed = (previous.warehouse_id, previous.product_id, previous.size) != (self.warehouse_id, self.product_id, self.size)
            if cell_changed:
                adjust_stock(previous.warehouse_id, previous.product_id, previous.size, previous.quantity)
                adjust_stock(self.warehouse_id, self.product_id, self.size, -self.quantity)
            elif previous.quantity != self.quantity:
                delta = self.quantity - previous.quantity
                adjust_stock(self.warehouse_id, self.product_id, self.size, -delta)


@receiver(post_delete, sender=Sale)
def _restore_stock_on_sale_delete(sender, instance, **kwargs):
    # A signal (not a Model.delete() override) so this also fires for the
    # admin's bulk "Eliminar seleccionados" action, which uses queryset.delete()
    # and would otherwise bypass any stock-reversion logic on the instance.
    adjust_stock(instance.warehouse_id, instance.product_id, instance.size, instance.quantity)
