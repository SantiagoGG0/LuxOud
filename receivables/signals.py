from django.db.models.signals import post_save
from django.dispatch import receiver

from sales.models import PAYMENT_CREDITO, Sale

from .models import STATUS_PENDIENTE, CollectionAccount


@receiver(post_save, sender=Sale)
def sync_collection_account(sender, instance, **kwargs):
    """Crea la Cuenta de cobro apenas la venta se marca a crédito. La fecha
    de cobro inicial es la misma fecha de venta — el dueño la ajusta a mano
    en Cuentas de cobro en cuanto sabe cómo va a pagar el cliente (un solo
    pago o varias cuotas), así que no se vuelve a tocar aquí después de
    creada la cuenta."""
    account = getattr(instance, "collection_account", None)

    if instance.payment_type != PAYMENT_CREDITO:
        # Sale is no longer on credit: drop the account unless it's already resolved.
        if account and account.status == STATUS_PENDIENTE:
            account.delete()
        return

    if account is None:
        CollectionAccount.objects.create(
            sale=instance,
            amount=instance.total,
            issue_date=instance.sale_date,
            due_date=instance.sale_date,
        )
    elif account.status == STATUS_PENDIENTE:
        account.amount = instance.total
        account.issue_date = instance.sale_date
        account.save(update_fields=["amount", "issue_date", "updated_at"])
