import django.db.models.deletion
from django.db import migrations, models


def populate_collection_account(apps, schema_editor):
    Installment = apps.get_model('receivables', 'Installment')
    for installment in Installment.objects.select_related('sale__collection_account'):
        account = getattr(installment.sale, 'collection_account', None)
        if account is not None:
            installment.collection_account_id = account.id
            installment.save(update_fields=['collection_account'])


class Migration(migrations.Migration):

    dependencies = [
        ('receivables', '0003_alter_collectionaccount_status_and_more'),
    ]

    operations = [
        migrations.AlterUniqueTogether(
            name='installment',
            unique_together=set(),
        ),
        migrations.AddField(
            model_name='installment',
            name='collection_account',
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.CASCADE, related_name='installments', to='receivables.collectionaccount', verbose_name='cuenta de cobro'),
        ),
        migrations.RunPython(populate_collection_account, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='installment',
            name='collection_account',
            field=models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='installments', to='receivables.collectionaccount', verbose_name='cuenta de cobro'),
        ),
        migrations.RemoveField(
            model_name='installment',
            name='sale',
        ),
        migrations.AlterUniqueTogether(
            name='installment',
            unique_together={('collection_account', 'number')},
        ),
        migrations.AlterModelOptions(
            name='installment',
            options={'ordering': ['collection_account', 'number'], 'verbose_name': 'cuota', 'verbose_name_plural': 'Cuotas'},
        ),
    ]
