from django.db import migrations


def backfill_purchase_warehouse(apps, schema_editor):
    Purchase = apps.get_model('purchases', 'Purchase')
    Warehouse = apps.get_model('warehouses', 'Warehouse')
    warehouse = Warehouse.objects.filter(name='Bodega Principal').first()
    if warehouse:
        Purchase.objects.filter(warehouse__isnull=True).update(warehouse=warehouse)


class Migration(migrations.Migration):

    dependencies = [
        ('purchases', '0002_historicalpurchase_warehouse_purchase_warehouse'),
        ('warehouses', '0002_seed_main_warehouse_and_stock'),
    ]

    operations = [
        migrations.RunPython(backfill_purchase_warehouse, migrations.RunPython.noop),
    ]
