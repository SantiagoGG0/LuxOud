from django.db import migrations


def seed_main_warehouse_and_stock(apps, schema_editor):
    """Crea la bodega por defecto y siembra sus existencias con el stock
    actual de cada producto (en su tamaño más pequeño disponible), sin
    volver a jugar el historial de compras/ventas."""
    Warehouse = apps.get_model('warehouses', 'Warehouse')
    Stock = apps.get_model('warehouses', 'Stock')
    Product = apps.get_model('catalog', 'Product')

    warehouse, _ = Warehouse.objects.get_or_create(name='Bodega Principal', defaults={'is_main': True})

    for product in Product.objects.all():
        sizes = sorted(int(ml) for ml in (product.sizes or {}).keys())
        size = sizes[0] if sizes else 0
        Stock.objects.get_or_create(warehouse=warehouse, product=product, size=size, defaults={'quantity': product.stock})


class Migration(migrations.Migration):

    dependencies = [
        ('warehouses', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(seed_main_warehouse_and_stock, migrations.RunPython.noop),
    ]
