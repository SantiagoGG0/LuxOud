from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('sales', '0005_alter_sale_warehouse'),
    ]

    operations = [
        migrations.RemoveField(
            model_name='sale',
            name='credit_days',
        ),
        migrations.RemoveField(
            model_name='sale',
            name='num_installments',
        ),
        migrations.RemoveField(
            model_name='historicalsale',
            name='credit_days',
        ),
        migrations.RemoveField(
            model_name='historicalsale',
            name='num_installments',
        ),
        migrations.AlterField(
            model_name='sale',
            name='payment_type',
            field=models.CharField(
                choices=[('contado', 'Contado'), ('contado_1d', 'Contado a 1 día'), ('credito', 'Crédito')],
                default='contado', max_length=10, verbose_name='forma de pago',
                help_text='Crédito: se administra después en Cuentas de cobro (ahí se decide si se paga de una vez o en varias cuotas).',
            ),
        ),
        migrations.AlterField(
            model_name='historicalsale',
            name='payment_type',
            field=models.CharField(
                choices=[('contado', 'Contado'), ('contado_1d', 'Contado a 1 día'), ('credito', 'Crédito')],
                default='contado', max_length=10, verbose_name='forma de pago',
                help_text='Crédito: se administra después en Cuentas de cobro (ahí se decide si se paga de una vez o en varias cuotas).',
            ),
        ),
    ]
