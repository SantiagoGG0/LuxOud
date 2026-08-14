import django.db.models.deletion
from django.db import migrations, models


def migrate_sizes_forward(apps, schema_editor):
    Product = apps.get_model('catalog', 'Product')
    ProductSize = apps.get_model('catalog', 'ProductSize')
    for product in Product.objects.all():
        for ml, price in (product.sizes or {}).items():
            ProductSize.objects.update_or_create(
                product=product, size=int(ml), defaults={'sale_price': int(price), 'purchase_price': 0},
            )


class Migration(migrations.Migration):

    dependencies = [
        ('catalog', '0003_historicalproduct_concentration_and_more'),
    ]

    operations = [
        migrations.CreateModel(
            name='ProductSize',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('size', models.PositiveIntegerField(verbose_name='tamaño (ml)')),
                ('purchase_price', models.PositiveIntegerField(default=0, verbose_name='precio de compra (COP)')),
                ('sale_price', models.PositiveIntegerField(verbose_name='precio de venta (COP)')),
                ('product', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='size_prices', to='catalog.product', verbose_name='fragancia')),
            ],
            options={
                'verbose_name': 'tamaño y precio',
                'verbose_name_plural': 'Tamaños y precios',
                'ordering': ['size'],
                'unique_together': {('product', 'size')},
            },
        ),
        migrations.RunPython(migrate_sizes_forward, migrations.RunPython.noop),
        migrations.RemoveField(
            model_name='product',
            name='sizes',
        ),
        migrations.RemoveField(
            model_name='historicalproduct',
            name='sizes',
        ),
    ]
