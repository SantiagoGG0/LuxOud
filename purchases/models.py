from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.utils import timezone
from simple_history.models import HistoricalRecords

from catalog.models import Product
from warehouses.models import Warehouse
from warehouses.services import adjust_stock


class Supplier(models.Model):
    name = models.CharField("nombre", max_length=120, unique=True)
    contact_phone = models.CharField("teléfono", max_length=30, blank=True)
    contact_email = models.EmailField("correo", blank=True)
    notes = models.TextField("notas", blank=True)
    created_at = models.DateTimeField("creado", auto_now_add=True)

    class Meta:
        verbose_name = "proveedor"
        verbose_name_plural = "Proveedores"
        ordering = ["name"]

    def __str__(self):
        return self.name


class Purchase(models.Model):
    """Una compra de inventario a un proveedor. Al guardarse, suma `quantity`
    al stock del producto; si se edita o elimina, el stock se ajusta para
    mantener la trazabilidad correcta del inventario."""

    supplier = models.ForeignKey(Supplier, verbose_name="proveedor", related_name="purchases", on_delete=models.PROTECT)
    product = models.ForeignKey(Product, verbose_name="fragancia", related_name="purchases", on_delete=models.PROTECT)
    warehouse = models.ForeignKey(Warehouse, verbose_name="bodega", related_name="purchases", on_delete=models.PROTECT)
    size = models.PositiveIntegerField("tamaño (ml)")
    quantity = models.PositiveIntegerField("cantidad comprada")
    unit_cost = models.PositiveIntegerField("costo unitario (COP)")
    purchase_date = models.DateField("fecha de compra", default=timezone.localdate)
    notes = models.TextField("notas", blank=True)
    created_at = models.DateTimeField("registrado", auto_now_add=True)
    updated_at = models.DateTimeField("actualizado", auto_now=True)

    history = HistoricalRecords()

    class Meta:
        verbose_name = "compra"
        verbose_name_plural = "Compras"
        ordering = ["-purchase_date", "-created_at"]

    def __str__(self):
        return f"Compra #{self.pk} — {self.product} x{self.quantity}"

    @property
    def total_cost(self):
        return self.quantity * self.unit_cost

    def clean(self):
        super().clean()
        if self.product_id and self.size:
            previous = Purchase.objects.filter(pk=self.pk).first() if self.pk else None
            same_cell = previous is not None and previous.product_id == self.product_id and previous.size == self.size
            if not same_cell and self.size not in self.product.available_sizes:
                raise ValidationError({"size": "Este tamaño no está definido para esta fragancia. Defínelo primero en Fragancias → Tamaños y precios."})

    def save(self, *args, **kwargs):
        previous = Purchase.objects.filter(pk=self.pk).first() if self.pk else None
        super().save(*args, **kwargs)

        if previous is None:
            adjust_stock(self.warehouse_id, self.product_id, self.size, self.quantity)
        else:
            cell_changed = (previous.warehouse_id, previous.product_id, previous.size) != (self.warehouse_id, self.product_id, self.size)
            if cell_changed:
                adjust_stock(previous.warehouse_id, previous.product_id, previous.size, -previous.quantity)
                adjust_stock(self.warehouse_id, self.product_id, self.size, self.quantity)
            elif previous.quantity != self.quantity:
                delta = self.quantity - previous.quantity
                adjust_stock(self.warehouse_id, self.product_id, self.size, delta)


@receiver(post_delete, sender=Purchase)
def _revert_stock_on_purchase_delete(sender, instance, **kwargs):
    # A signal (not a Model.delete() override) so this also fires for the
    # admin's bulk "Eliminar seleccionados" action, which uses queryset.delete()
    # and would otherwise bypass any stock-reversion logic on the instance.
    adjust_stock(instance.warehouse_id, instance.product_id, instance.size, -instance.quantity)
