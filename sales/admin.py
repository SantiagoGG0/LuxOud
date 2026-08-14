from django.contrib import admin
from django.utils.html import format_html
from simple_history.admin import SimpleHistoryAdmin

from luxoud.admin_utils import ThousandsFormattedAdminMixin
from luxoud.excel_export import ExcelColumn, ExcelExportAdminMixin

from .models import PAYMENT_CREDITO, Sale

STATUS_LABELS = {"pendiente": "Pendiente", "abonada": "Abonada", "pagada": "Pagada", "cancelada": "Cancelada"}
STATUS_CSS = {"pendiente": "lux-badge--warn", "abonada": "lux-badge--warn", "pagada": "lux-badge--ok", "cancelada": "lux-badge--muted"}


@admin.register(Sale)
class SaleAdmin(ThousandsFormattedAdminMixin, ExcelExportAdminMixin, SimpleHistoryAdmin):
    list_display = (
        "id", "product", "warehouse", "size", "quantity", "unit_price_display", "total_display",
        "channel", "payment_badge", "installments_display", "customer_name", "sale_date", "collection_status",
    )
    list_filter = ("warehouse", "channel", "payment_type", "sale_date")
    search_fields = ("product__name", "product__brand__name", "customer_name", "customer_phone")
    autocomplete_fields = ("product", "warehouse")
    date_hierarchy = "sale_date"
    fieldsets = (
        ("Producto y bodega", {"fields": ("product", "warehouse", "size", "quantity", "unit_price")}),
        ("Cliente y canal", {"fields": ("channel", "customer_name", "customer_phone")}),
        (
            "Pago",
            {
                "fields": ("sale_date", "payment_type"),
                "description": (
                    "Si la forma de pago es Crédito, se crea automáticamente una Cuenta de cobro. "
                    "Ahí (Cuentas de cobro) se decide después, según cómo pague el cliente, si se cobra de una "
                    "sola vez o en varias cuotas — no hace falta definir plazo ni cuotas en este formulario."
                ),
            },
        ),
        ("Notas", {"fields": ("notes",)}),
    )

    class Media:
        js = ("js/admin-smart-forms.js",)

    @admin.display(description="precio unitario")
    def unit_price_display(self, obj):
        return f"${obj.unit_price:,.0f}".replace(",", ".")

    @admin.display(description="total")
    def total_display(self, obj):
        return f"${obj.total:,.0f}".replace(",", ".")

    @admin.display(description="pago")
    def payment_badge(self, obj):
        color = "#92600a" if obj.payment_type == PAYMENT_CREDITO else "#4a4a4a"
        return format_html('<span class="lux-badge" style="background:#ececec;color:{}">{}</span>', color, obj.get_payment_type_display())

    @admin.display(description="cuotas")
    def installments_display(self, obj):
        account = getattr(obj, "collection_account", None)
        if not account:
            return "—"
        total = account.installments.count()
        if not total:
            return "Sin definir"
        paid = account.installments.filter(is_paid=True).count()
        return f"{paid}/{total} pagadas"

    @admin.display(description="cuenta de cobro")
    def collection_status(self, obj):
        account = getattr(obj, "collection_account", None)
        if not account:
            return "—"
        if account.is_overdue:
            return format_html('<span class="lux-badge lux-badge--danger">Vencida · {}</span>', account.due_date)
        return format_html('<span class="lux-badge {}">{} · saldo {}</span>', STATUS_CSS[account.status], STATUS_LABELS[account.status], f"${account.balance:,.0f}".replace(",", "."))

    excel_title = "Ventas"
    excel_columns = [
        ExcelColumn("date", "Fecha", lambda s: s.sale_date, number_format="dd/mm/yyyy"),
        ExcelColumn("warehouse", "Bodega", lambda s: s.warehouse.name),
        ExcelColumn("brand", "Marca", lambda s: s.product.brand.name),
        ExcelColumn("product", "Fragancia", lambda s: s.product.name),
        ExcelColumn("size", "Tamaño (ml)", lambda s: s.size, number_format="0"),
        ExcelColumn("quantity", "Cantidad", lambda s: s.quantity, number_format="#,##0", totals=True),
        ExcelColumn("unit_price", "Precio unitario (COP)", lambda s: s.unit_price, number_format="#,##0"),
        ExcelColumn("total", "Total (COP)", lambda s: s.total, number_format="#,##0", totals=True),
        ExcelColumn("channel", "Canal", lambda s: s.get_channel_display()),
        ExcelColumn("customer_name", "Cliente", lambda s: s.customer_name),
        ExcelColumn("customer_phone", "Teléfono", lambda s: s.customer_phone),
        ExcelColumn("payment_type", "Forma de pago", lambda s: s.get_payment_type_display()),
        ExcelColumn("notes", "Notas", lambda s: s.notes),
    ]
