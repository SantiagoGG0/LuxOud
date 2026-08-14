from django.db import models


def adjust_stock(warehouse_id, product_id, size, delta):
    """Suma `delta` (puede ser negativo) a la celda de existencia
    (bodega, producto, tamaño), creándola en cero si no existe, y
    sincroniza el agregado `Product.stock`. Único punto donde Compras,
    Ventas y Traslados tocan `Stock` — evita triplicar esta lógica."""
    from .models import Stock

    stock, _ = Stock.objects.get_or_create(warehouse_id=warehouse_id, product_id=product_id, size=size)
    Stock.objects.filter(pk=stock.pk).update(quantity=models.F("quantity") + delta)
    resync_product_stock(product_id)


def available_for_transfer(origin_warehouse_id, product_id, size, already_deducted=0):
    """Cuánto de (producto, tamaño) puede salir de `origin_warehouse_id`:
    el stock actual más lo que ya se le había descontado a la fila que se
    está editando (para no penalizarla dos veces). Usado tanto por
    `TransferItem.clean()` (una fila) como por el `clean()` del formset de
    `TransferItemInline` (varias filas del mismo traslado a la vez)."""
    from .models import Stock

    current_qty = Stock.objects.filter(
        warehouse_id=origin_warehouse_id, product_id=product_id, size=size,
    ).values_list("quantity", flat=True).first() or 0
    return current_qty + already_deducted


def resync_product_stock(product_id):
    """Recalcula `Product.stock` como la suma de todas sus celdas `Stock`
    (todas las bodegas y tamaños). Es la fuente de verdad para el stock
    agregado que sigue leyendo el catálogo público."""
    from catalog.models import Product
    from .models import Stock

    total = Stock.objects.filter(product_id=product_id).aggregate(total=models.Sum("quantity"))["total"] or 0
    Product.objects.filter(pk=product_id).update(stock=total)
