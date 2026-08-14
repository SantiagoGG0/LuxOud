from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from luxoud.admin_utils import ThousandsFormattedAdminMixin
from luxoud.excel_export import ExcelColumn, ExcelExportAdminMixin

from .models import Purchase, Supplier


def money(value):
    return f"${value:,.0f}".replace(",", ".")


@admin.register(Supplier)
class SupplierAdmin(ThousandsFormattedAdminMixin, admin.ModelAdmin):
    list_display = ("name", "contact_phone", "contact_email", "purchase_count")
    search_fields = ("name", "contact_phone", "contact_email")

    @admin.display(description="compras registradas")
    def purchase_count(self, obj):
        return obj.purchases.count()


@admin.register(Purchase)
class PurchaseAdmin(ThousandsFormattedAdminMixin, ExcelExportAdminMixin, SimpleHistoryAdmin):
    list_display = ("id", "product", "warehouse", "supplier", "size", "quantity", "unit_cost_display", "total_cost_display", "purchase_date")
    list_filter = ("warehouse", "supplier", "purchase_date")
    search_fields = ("product__name", "product__brand__name", "supplier__name")
    autocomplete_fields = ("product", "supplier", "warehouse")
    date_hierarchy = "purchase_date"
    fieldsets = (
        ("Proveedor, producto y bodega", {"fields": ("supplier", "product", "warehouse", "size")}),
        ("Cantidad y costo", {"fields": ("quantity", "unit_cost")}),
        ("Detalle", {"fields": ("purchase_date", "notes")}),
    )

    class Media:
        js = ("js/admin-smart-forms.js",)

    excel_title = "Compras"
    excel_columns = [
        ExcelColumn("date", "Fecha", lambda p: p.purchase_date, number_format="dd/mm/yyyy"),
        ExcelColumn("supplier", "Proveedor", lambda p: p.supplier.name),
        ExcelColumn("warehouse", "Bodega", lambda p: p.warehouse.name),
        ExcelColumn("brand", "Marca", lambda p: p.product.brand.name),
        ExcelColumn("product", "Fragancia", lambda p: p.product.name),
        ExcelColumn("size", "Tamaño (ml)", lambda p: p.size, number_format="0"),
        ExcelColumn("quantity", "Cantidad", lambda p: p.quantity, number_format="#,##0", totals=True),
        ExcelColumn("unit_cost", "Costo unitario (COP)", lambda p: p.unit_cost, number_format="#,##0"),
        ExcelColumn("total_cost", "Costo total (COP)", lambda p: p.total_cost, number_format="#,##0", totals=True),
        ExcelColumn("notes", "Notas", lambda p: p.notes),
    ]

    @admin.display(description="costo unitario")
    def unit_cost_display(self, obj):
        return money(obj.unit_cost)

    @admin.display(description="costo total")
    def total_cost_display(self, obj):
        return money(obj.total_cost)
