from django.contrib import admin
from django.utils import timezone
from django.utils.html import format_html
from simple_history.admin import SimpleHistoryAdmin

from luxoud.admin_utils import ThousandsFormattedAdminMixin

from .models import (
    STATUS_ABONADA,
    STATUS_CANCELADA,
    STATUS_PAGADA,
    STATUS_PENDIENTE,
    CollectionAccount,
    Installment,
    Payment,
)

STATUS_LABELS = {STATUS_PENDIENTE: "Pendiente", STATUS_ABONADA: "Abonada parcialmente", STATUS_PAGADA: "Pagada", STATUS_CANCELADA: "Cancelada"}
STATUS_CSS = {STATUS_PENDIENTE: "lux-badge--warn", STATUS_ABONADA: "lux-badge--warn", STATUS_PAGADA: "lux-badge--ok", STATUS_CANCELADA: "lux-badge--muted"}
OPEN_STATUSES = (STATUS_PENDIENTE, STATUS_ABONADA)


def money(value):
    return f"${value:,.0f}".replace(",", ".")


class OverdueFilter(admin.SimpleListFilter):
    title = "vencimiento"
    parameter_name = "vencimiento"

    def lookups(self, request, model_admin):
        return [("vencidas", "Vencidas"), ("proximas_7", "Vencen en 7 días"), ("al_dia", "Al día")]

    def queryset(self, request, queryset):
        today = timezone.localdate()
        if self.value() == "vencidas":
            return queryset.filter(status__in=OPEN_STATUSES, due_date__lt=today)
        if self.value() == "proximas_7":
            return queryset.filter(status__in=OPEN_STATUSES, due_date__gte=today, due_date__lte=today + timezone.timedelta(days=7))
        if self.value() == "al_dia":
            return queryset.exclude(status__in=OPEN_STATUSES, due_date__lt=today)
        return queryset


class PaymentInline(ThousandsFormattedAdminMixin, admin.TabularInline):
    model = Payment
    extra = 1
    fields = ("amount", "payment_date", "installment", "notes")
    readonly_fields = ("installment",)

    def get_formset(self, request, obj=None, **kwargs):
        formset = super().get_formset(request, obj, **kwargs)
        # Suggest the outstanding balance as the amount for the *next* abono —
        # "¿realizar primer abono?" pre-filled with the full balance; the user
        # can accept it (pays in full) or type a smaller partial amount, then
        # repeat the same for what's left.
        if obj is not None and obj.balance > 0:
            formset.form.base_fields["amount"].initial = obj.balance
        return formset


class InstallmentInline(ThousandsFormattedAdminMixin, admin.TabularInline):
    model = Installment
    extra = 0
    fields = ("number", "due_date", "amount", "is_paid", "paid_date", "notes")

    def get_formset(self, request, obj=None, **kwargs):
        formset = super().get_formset(request, obj, **kwargs)
        # Igual que PaymentInline: sugiere el número de cuota siguiente y el
        # saldo todavía sin repartir entre cuotas para la próxima que se
        # agregue — el usuario puede aceptarlo o escribir otro monto/número.
        if obj is not None:
            existing = list(obj.installments.all())
            remaining = obj.amount - sum(i.amount for i in existing)
            if remaining > 0:
                formset.form.base_fields["amount"].initial = remaining
            formset.form.base_fields["number"].initial = len(existing) + 1
        return formset


@admin.register(CollectionAccount)
class CollectionAccountAdmin(ThousandsFormattedAdminMixin, SimpleHistoryAdmin):
    list_display = ("id", "customer", "product_display", "amount_display", "paid_display", "balance_display", "issue_date", "due_date", "days_remaining_display", "status_badge")
    list_filter = (OverdueFilter, "status")
    search_fields = ("sale__customer_name", "sale__customer_phone", "sale__product__name")
    date_hierarchy = "due_date"
    ordering = ["due_date"]
    readonly_fields = ("amount", "issue_date", "sale", "balance_summary", "paid_at")
    fieldsets = (
        (None, {"fields": ("balance_summary",)}),
        ("Cuenta", {"fields": ("sale", "amount", "issue_date", "due_date", "status", "paid_at")}),
        ("Notas", {"fields": ("notes",)}),
    )
    actions = ["mark_as_paid"]
    inlines = [InstallmentInline, PaymentInline]

    def has_add_permission(self, request):
        # Collection accounts are only ever created automatically from a credit Sale.
        return False

    @admin.display(description="Abonos")
    def balance_summary(self, obj):
        if obj.balance <= 0:
            return format_html('<strong style="color:#1e6b34">✓ Cuenta pagada por completo.</strong>')
        already = obj.total_paid
        prompt = "¿Realizar el primer abono?" if already == 0 else "¿Realizar el siguiente abono?"
        return format_html(
            "<strong>{}</strong><br>Saldo pendiente: <strong>{}</strong> de {} totales"
            "{}"
            "<br><span style='color:#8a8a8a'>Para un solo pago: agrega el abono abajo en \"Abonos\" — ya viene "
            "sugerido por el saldo completo; cámbialo si es parcial y repite para el resto. Para varias cuotas: "
            "defínelas en \"Cuotas\" (número, fecha y monto que acordaste con el cliente) y márcalas pagadas a "
            "medida que se cobren — el abono correspondiente se registra solo.</span>",
            prompt, money(obj.balance), money(obj.amount),
            format_html(" (ya abonado: {})", money(already)) if already else "",
        )

    @admin.display(description="cliente")
    def customer(self, obj):
        return obj.sale.customer_name or "Sin nombre"

    @admin.display(description="fragancia")
    def product_display(self, obj):
        return f"{obj.sale.product} ({obj.sale.size}ml) x{obj.sale.quantity}"

    @admin.display(description="monto")
    def amount_display(self, obj):
        return money(obj.amount)

    @admin.display(description="abonado")
    def paid_display(self, obj):
        return money(obj.total_paid)

    @admin.display(description="saldo")
    def balance_display(self, obj):
        return money(obj.balance)

    @admin.display(description="días restantes")
    def days_remaining_display(self, obj):
        if obj.status not in OPEN_STATUSES:
            return "—"
        d = obj.days_remaining
        return f"{d} días" if d >= 0 else f"{abs(d)} días vencida"

    @admin.display(description="estado")
    def status_badge(self, obj):
        if obj.is_overdue:
            return format_html('<span class="lux-badge lux-badge--danger">Vencida</span>')
        return format_html('<span class="lux-badge {}">{}</span>', STATUS_CSS[obj.status], STATUS_LABELS[obj.status])

    @admin.action(description="Marcar seleccionadas como pagadas (abona el saldo restante)")
    def mark_as_paid(self, request, queryset):
        count = 0
        for account in queryset.filter(status__in=OPEN_STATUSES):
            account.mark_paid()
            count += 1
        self.message_user(request, f"{count} cuenta(s) de cobro marcada(s) como pagadas.")


@admin.register(Installment)
class InstallmentAdmin(ThousandsFormattedAdminMixin, admin.ModelAdmin):
    list_display = ("collection_account", "number", "due_date", "amount_display", "is_paid", "overdue_display")
    list_filter = ("is_paid", "due_date")
    search_fields = ("collection_account__sale__customer_name", "collection_account__sale__product__name")
    autocomplete_fields = ("collection_account",)

    @admin.display(description="monto")
    def amount_display(self, obj):
        return money(obj.amount)

    @admin.display(description="vencida", boolean=True)
    def overdue_display(self, obj):
        return obj.is_overdue


@admin.register(Payment)
class PaymentAdmin(ThousandsFormattedAdminMixin, admin.ModelAdmin):
    list_display = ("id", "collection_account", "amount_display", "payment_date", "installment", "created_at")
    list_filter = ("payment_date",)
    search_fields = ("collection_account__sale__customer_name", "collection_account__sale__product__name")
    autocomplete_fields = ("collection_account", "installment")
    date_hierarchy = "payment_date"

    @admin.display(description="monto")
    def amount_display(self, obj):
        return money(obj.amount)
