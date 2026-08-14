import datetime

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver
from django.utils import timezone
from simple_history.models import HistoricalRecords

from sales.models import Sale

STATUS_PENDIENTE = "pendiente"
STATUS_ABONADA = "abonada"
STATUS_PAGADA = "pagada"
STATUS_CANCELADA = "cancelada"
STATUS_CHOICES = [
    (STATUS_PENDIENTE, "Pendiente"),
    (STATUS_ABONADA, "Abonada parcialmente"),
    (STATUS_PAGADA, "Pagada"),
    (STATUS_CANCELADA, "Cancelada"),
]


class CollectionAccount(models.Model):
    """Cuenta de cobro generada automáticamente cuando una Venta se hace a
    crédito. `due_date` = fecha de venta + plazo en días elegido por el
    usuario. Mientras esté pendiente, se recalcula si la venta cambia.

    El saldo se lleva mediante `Payment` (abonos); el estado se recalcula
    solo a partir de la suma de abonos registrados — nunca se asigna a mano,
    salvo "cancelada", para mantener la trazabilidad del cobro."""

    sale = models.OneToOneField(Sale, verbose_name="venta", related_name="collection_account", on_delete=models.CASCADE)
    amount = models.PositiveIntegerField("monto (COP)")
    issue_date = models.DateField("fecha de emisión")
    due_date = models.DateField("fecha de cobro")
    status = models.CharField("estado", max_length=12, choices=STATUS_CHOICES, default=STATUS_PENDIENTE)
    paid_at = models.DateTimeField("pagada el", null=True, blank=True)
    notes = models.TextField("notas", blank=True)

    created_at = models.DateTimeField("creado", auto_now_add=True)
    updated_at = models.DateTimeField("actualizado", auto_now=True)

    history = HistoricalRecords()

    class Meta:
        verbose_name = "cuenta de cobro"
        verbose_name_plural = "Cuentas de cobro"
        ordering = ["due_date"]

    def __str__(self):
        customer = self.sale.customer_name or "Cliente sin nombre"
        return f"Cuenta de cobro #{self.pk} — {customer} — {self.due_date}"

    @property
    def days_remaining(self):
        return (self.due_date - timezone.localdate()).days

    @property
    def total_paid(self):
        return self.payments.aggregate(total=models.Sum("amount"))["total"] or 0

    @property
    def balance(self):
        return max(self.amount - self.total_paid, 0)

    @property
    def is_overdue(self):
        return self.status in (STATUS_PENDIENTE, STATUS_ABONADA) and self.due_date < timezone.localdate() and self.balance > 0

    def recompute_status(self):
        """Deriva el estado (pendiente/abonada/pagada) a partir de los abonos
        registrados. No toca 'cancelada', que es la única decisión manual."""
        if self.status == STATUS_CANCELADA:
            return
        paid = self.total_paid
        if paid <= 0:
            new_status, paid_at = STATUS_PENDIENTE, None
        elif paid < self.amount:
            new_status, paid_at = STATUS_ABONADA, None
        else:
            new_status = STATUS_PAGADA
            paid_at = self.paid_at or timezone.now()
        if new_status != self.status or paid_at != self.paid_at:
            self.status = new_status
            self.paid_at = paid_at
            self.save(update_fields=["status", "paid_at", "updated_at"])

    def mark_paid(self):
        """Atajo administrativo: abona el saldo restante completo hoy mismo,
        dejando el registro en el libro de abonos igual que un pago manual."""
        balance = self.balance
        if balance > 0:
            Payment.objects.create(collection_account=self, amount=balance, payment_date=timezone.localdate(), notes="Marcado como pagada (saldo completo).")
        else:
            self.recompute_status()

    def sync_installments_from_payments(self):
        """Un abono no siempre se registra marcando una cuota puntual — a
        veces se abona directo a la cuenta. Esta función mantiene las cuotas
        en sincronía con el dinero realmente recibido: si lo abonado (sin
        importar cómo se registró) ya cubre el monto acumulado de las
        primeras cuotas, esas cuotas quedan marcadas como pagadas — usando
        `.update()` (bulk), que no dispara la señal que crearía un abono
        duplicado, porque ese dinero ya está contado."""
        installments = list(self.installments.order_by("number"))
        if not installments:
            return
        total_paid = self.total_paid
        last_payment_date = self.payments.order_by("-payment_date").values_list("payment_date", flat=True).first()

        cumulative = 0
        to_mark_paid = []
        to_unmark = []
        for inst in installments:
            cumulative += inst.amount
            covered = cumulative <= total_paid
            if covered and not inst.is_paid:
                to_mark_paid.append(inst.pk)
            elif not covered and inst.is_paid and not inst.payments.exists():
                # Only auto-unmark cuotas that were auto-marked here (no abono
                # of their own) — never touch one paid through its own record.
                to_unmark.append(inst.pk)

        if to_mark_paid:
            Installment.objects.filter(pk__in=to_mark_paid).update(
                is_paid=True, paid_date=last_payment_date or timezone.localdate(),
            )
        if to_unmark:
            Installment.objects.filter(pk__in=to_unmark).update(is_paid=False, paid_date=None)

    @staticmethod
    def due_date_for(sale):
        return sale.sale_date + datetime.timedelta(days=sale.credit_days)


class Installment(models.Model):
    """Cuota: plan de pago parcial definido por el dueño desde la Cuenta de
    cobro, según cómo el cliente vaya a pagar (un solo pago o varias cuotas
    con sus propias fechas y montos). Al marcarla pagada, genera
    automáticamente el Abono correspondiente en la Cuenta de cobro, en la
    fecha real de pago."""

    collection_account = models.ForeignKey(CollectionAccount, verbose_name="cuenta de cobro", related_name="installments", on_delete=models.CASCADE)
    number = models.PositiveIntegerField("cuota #")
    due_date = models.DateField("fecha de pago programada")
    amount = models.PositiveIntegerField("monto (COP)")
    is_paid = models.BooleanField("pagada", default=False)
    paid_date = models.DateField("fecha real de pago", null=True, blank=True)
    notes = models.TextField("notas", blank=True)

    class Meta:
        verbose_name = "cuota"
        verbose_name_plural = "Cuotas"
        ordering = ["collection_account", "number"]
        unique_together = [("collection_account", "number")]

    def __str__(self):
        return f"Cuota {self.number} — {self.collection_account} — {self.due_date}"

    @property
    def is_overdue(self):
        return not self.is_paid and self.due_date < timezone.localdate()

    def clean(self):
        super().clean()
        if self.collection_account_id:
            other_total = Installment.objects.filter(collection_account=self.collection_account).exclude(pk=self.pk).aggregate(total=models.Sum("amount"))["total"] or 0
            if other_total + self.amount > self.collection_account.amount:
                raise ValidationError({"amount": f"La suma de las cuotas ({other_total + self.amount}) supera el total de la cuenta de cobro ({self.collection_account.amount})."})


@receiver(post_save, sender=Installment)
def _sync_payment_for_installment(sender, instance, **kwargs):
    account = instance.collection_account
    existing_payment = account.payments.filter(installment=instance).first()

    if instance.is_paid and not existing_payment:
        Payment.objects.create(
            collection_account=account,
            installment=instance,
            amount=instance.amount,
            payment_date=instance.paid_date or timezone.localdate(),
            notes=f"Abono automático por cuota #{instance.number}.",
        )
    elif not instance.is_paid and existing_payment:
        existing_payment.delete()


class Payment(models.Model):
    """Abono: pago parcial o total registrado contra una Cuenta de cobro."""

    collection_account = models.ForeignKey(CollectionAccount, verbose_name="cuenta de cobro", related_name="payments", on_delete=models.CASCADE)
    installment = models.ForeignKey(Installment, verbose_name="cuota", related_name="payments", null=True, blank=True, on_delete=models.SET_NULL)
    amount = models.PositiveIntegerField("monto abonado (COP)")
    payment_date = models.DateField("fecha del abono", default=timezone.localdate)
    notes = models.TextField("notas", blank=True)
    created_at = models.DateTimeField("registrado", auto_now_add=True)

    class Meta:
        verbose_name = "abono"
        verbose_name_plural = "Abonos"
        ordering = ["-payment_date", "-created_at"]

    def __str__(self):
        return f"Abono de ${self.amount:,.0f} — {self.collection_account}".replace(",", ".")


@receiver(post_save, sender=Payment)
def _recompute_account_on_payment_save(sender, instance, **kwargs):
    instance.collection_account.recompute_status()
    instance.collection_account.sync_installments_from_payments()


@receiver(post_delete, sender=Payment)
def _recompute_account_on_payment_delete(sender, instance, **kwargs):
    # instance.collection_account_id still points to a valid account (deleting
    # a Payment never cascades to the account), so a fresh fetch is safe here.
    try:
        account = CollectionAccount.objects.get(pk=instance.collection_account_id)
    except CollectionAccount.DoesNotExist:
        return
    account.recompute_status()
    account.sync_installments_from_payments()
