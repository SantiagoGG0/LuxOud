from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.utils import timezone
from simple_history.models import HistoricalRecords

from .services import adjust_stock, available_for_transfer, resync_product_stock


class Warehouse(models.Model):
    name = models.CharField("nombre", max_length=80, unique=True)
    address = models.CharField("dirección", max_length=200, blank=True)
    is_main = models.BooleanField("bodega principal", default=False, help_text="La bodega por defecto para compras/ventas nuevas.")
    is_active = models.BooleanField("activa", default=True)
    notes = models.TextField("notas", blank=True)
    created_at = models.DateTimeField("creada", auto_now_add=True)

    class Meta:
        verbose_name = "bodega"
        verbose_name_plural = "Bodegas"
        ordering = ["-is_main", "name"]

    def __str__(self):
        return self.name if self.is_active else f"{self.name} (inactiva)"


class Stock(models.Model):
    """Existencia real de un producto+tamaño en una bodega. Es la fuente de
    verdad del inventario; `Product.stock` es un agregado desnormalizado que
    se recalcula desde aquí (ver `warehouses.services.resync_product_stock`)
    porque el catálogo público sigue filtrando/leyendo `Product.stock`
    directamente."""

    warehouse = models.ForeignKey(Warehouse, verbose_name="bodega", related_name="stocks", on_delete=models.PROTECT)
    product = models.ForeignKey("catalog.Product", verbose_name="fragancia", related_name="warehouse_stocks", on_delete=models.CASCADE)
    size = models.PositiveIntegerField("tamaño (ml)")
    quantity = models.PositiveIntegerField("cantidad", default=0)
    updated_at = models.DateTimeField("actualizado", auto_now=True)

    class Meta:
        verbose_name = "existencia"
        verbose_name_plural = "Existencias"
        unique_together = ("warehouse", "product", "size")
        ordering = ["warehouse__name", "product__brand__name", "product__name", "size"]

    def __str__(self):
        return f"{self.warehouse} — {self.product} ({self.size}ml): {self.quantity}"

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        resync_product_stock(self.product_id)


@receiver(post_delete, sender=Stock)
def _resync_product_on_stock_delete(sender, instance, **kwargs):
    resync_product_stock(instance.product_id)


class Transfer(models.Model):
    """Traslado de mercancía entre dos bodegas. La trazabilidad del
    movimiento vive en sus `TransferItem` (qué, cuánto, entre qué bodegas y
    cuándo) más el historial de `simple_history`."""

    origin_warehouse = models.ForeignKey(Warehouse, verbose_name="bodega de origen", related_name="transfers_out", on_delete=models.PROTECT)
    destination_warehouse = models.ForeignKey(Warehouse, verbose_name="bodega de destino", related_name="transfers_in", on_delete=models.PROTECT)
    transfer_date = models.DateField("fecha de traslado", default=timezone.localdate)
    notes = models.TextField("notas", blank=True)
    created_at = models.DateTimeField("registrado", auto_now_add=True)
    updated_at = models.DateTimeField("actualizado", auto_now=True)

    history = HistoricalRecords()

    class Meta:
        verbose_name = "traslado"
        verbose_name_plural = "Traslados"
        ordering = ["-transfer_date", "-created_at"]

    def __str__(self):
        return f"Traslado #{self.pk} — {self.origin_warehouse} → {self.destination_warehouse}"

    def clean(self):
        super().clean()
        if self.origin_warehouse_id and self.destination_warehouse_id and self.origin_warehouse_id == self.destination_warehouse_id:
            raise ValidationError({"destination_warehouse": "La bodega de destino debe ser diferente a la de origen."})
        if self.pk:
            previous = Transfer.objects.filter(pk=self.pk).first()
            changed = previous and (
                previous.origin_warehouse_id != self.origin_warehouse_id
                or previous.destination_warehouse_id != self.destination_warehouse_id
            )
            if changed and self.items.exists():
                raise ValidationError(
                    "No se puede cambiar la bodega de origen/destino de un traslado que ya tiene artículos. "
                    "Crea un nuevo traslado en su lugar."
                )


class TransferItem(models.Model):
    transfer = models.ForeignKey(Transfer, verbose_name="traslado", related_name="items", on_delete=models.CASCADE)
    product = models.ForeignKey("catalog.Product", verbose_name="fragancia", related_name="transfer_items", on_delete=models.PROTECT)
    size = models.PositiveIntegerField("tamaño (ml)")
    quantity = models.PositiveIntegerField("cantidad")

    class Meta:
        verbose_name = "artículo del traslado"
        verbose_name_plural = "Artículos del traslado"

    def __str__(self):
        return f"{self.product} ({self.size}ml) x{self.quantity}"

    def _previous_state(self):
        return TransferItem.objects.filter(pk=self.pk).first() if self.pk else None

    def clean(self):
        super().clean()
        # No usar self.transfer_id: cuando el Traslado se crea junto con sus
        # artículos en la misma petición del admin, el Traslado todavía no
        # tiene pk en el momento en que se valida el formset (se guarda
        # después), así que transfer_id vendría en None y esto se saltaría
        # toda la validación en el caso más común — crear un traslado nuevo
        # con sus filas de una vez. self.transfer sí está disponible: el
        # formset ya lo asignó en memoria aunque el padre no esté guardado.
        transfer = getattr(self, "transfer", None)
        if transfer is not None and self.product_id and self.size:
            previous = self._previous_state()
            same_cell = previous is not None and previous.product_id == self.product_id and previous.size == self.size
            already_deducted = previous.quantity if same_cell else 0
            if not same_cell and self.size not in self.product.available_sizes:
                raise ValidationError({"size": "Este tamaño no está definido para esta fragancia. Defínelo primero en Fragancias → Tamaños y precios."})
            available = available_for_transfer(transfer.origin_warehouse_id, self.product_id, self.size, already_deducted)
            if self.quantity > available:
                raise ValidationError({"quantity": f"Stock insuficiente en la bodega de origen. Disponible: {available} unidades."})

    def save(self, *args, **kwargs):
        previous = self._previous_state()
        super().save(*args, **kwargs)

        origin_id = self.transfer.origin_warehouse_id
        destination_id = self.transfer.destination_warehouse_id

        if previous is None:
            adjust_stock(origin_id, self.product_id, self.size, -self.quantity)
            adjust_stock(destination_id, self.product_id, self.size, self.quantity)
        else:
            cell_changed = previous.product_id != self.product_id or previous.size != self.size
            if cell_changed:
                adjust_stock(origin_id, previous.product_id, previous.size, previous.quantity)
                adjust_stock(destination_id, previous.product_id, previous.size, -previous.quantity)
                adjust_stock(origin_id, self.product_id, self.size, -self.quantity)
                adjust_stock(destination_id, self.product_id, self.size, self.quantity)
            elif previous.quantity != self.quantity:
                delta = self.quantity - previous.quantity
                adjust_stock(origin_id, self.product_id, self.size, -delta)
                adjust_stock(destination_id, self.product_id, self.size, delta)


@receiver(post_delete, sender=TransferItem)
def _revert_stock_on_transfer_item_delete(sender, instance, **kwargs):
    # `instance.transfer` sigue existiendo en este punto: el Collector de Django
    # borra los hijos (TransferItem) antes que el padre (Transfer) dentro de la
    # misma transacción, igual que post_delete de Purchase/Sale revierte stock
    # también en borrados masivos desde el admin.
    adjust_stock(instance.transfer.origin_warehouse_id, instance.product_id, instance.size, instance.quantity)
    adjust_stock(instance.transfer.destination_warehouse_id, instance.product_id, instance.size, -instance.quantity)
