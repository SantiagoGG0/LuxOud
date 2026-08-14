from django.db import migrations


def backfill_sale_warehouse(apps, schema_editor):
    Sale = apps.get_model('sales', 'Sale')
    Warehouse = apps.get_model('warehouses', 'Warehouse')
    warehouse = Warehouse.objects.filter(name='Bodega Principal').first()
    if warehouse:
        Sale.objects.filter(warehouse__isnull=True).update(warehouse=warehouse)


class Migration(migrations.Migration):

    dependencies = [
        ('sales', '0003_historicalsale_warehouse_sale_warehouse'),
        ('warehouses', '0002_seed_main_warehouse_and_stock'),
    ]

    operations = [
        migrations.RunPython(backfill_sale_warehouse, migrations.RunPython.noop),
    ]
