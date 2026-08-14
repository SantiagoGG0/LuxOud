from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from luxoud.admin_utils import ThousandsFormattedAdminMixin
from luxoud.excel_export import ExcelColumn, ExcelExportAdminMixin

from .models import Stock, Transfer, TransferItem, Warehouse


@admin.register(Warehouse)
class WarehouseAdmin(admin.ModelAdmin):
    list_display = ("name", "address", "is_main", "is_active", "stock_cells")
    list_filter = ("is_active",)
    search_fields = ("name", "address")

    @admin.display(description="celdas de existencia")
    def stock_cells(self, obj):
        return obj.stocks.count()


@admin.register(Stock)
class StockAdmin(ThousandsFormattedAdminMixin, ExcelExportAdminMixin, admin.ModelAdmin):
    list_display = ("warehouse", "product", "size", "quantity", "updated_at")
    list_filter = ("warehouse", "product__brand")
    search_fields = ("product__name", "product__brand__name", "warehouse__name")
    autocomplete_fields = ("product", "warehouse")

    excel_title = "Inventario por bodega"
    excel_columns = [
        ExcelColumn("warehouse", "Bodega", lambda s: s.warehouse.name),
        ExcelColumn("brand", "Marca", lambda s: s.product.brand.name),
        ExcelColumn("product", "Fragancia", lambda s: s.product.name),
        ExcelColumn("size", "Tamaño (ml)", lambda s: s.size, number_format="0"),
        ExcelColumn("quantity", "Cantidad", lambda s: s.quantity, number_format="#,##0", totals=True),
        ExcelColumn("country", "País", lambda s: s.product.country),
        ExcelColumn("concentration", "Concentración", lambda s: s.product.get_concentration_display() if s.product.concentration else ""),
        ExcelColumn("updated_at", "Última actualización", lambda s: s.updated_at.replace(tzinfo=None), number_format="dd/mm/yyyy hh:mm"),
    ]


class TransferItemInline(ThousandsFormattedAdminMixin, admin.TabularInline):
    model = TransferItem
    extra = 1
    fields = ("product", "size", "quantity")
    autocomplete_fields = ("product",)


@admin.register(Transfer)
class TransferAdmin(ExcelExportAdminMixin, SimpleHistoryAdmin):
    list_display = ("id", "origin_warehouse", "destination_warehouse", "transfer_date", "item_count")
    list_filter = ("origin_warehouse", "destination_warehouse", "transfer_date")
    search_fields = ("origin_warehouse__name", "destination_warehouse__name", "items__product__name")
    date_hierarchy = "transfer_date"
    autocomplete_fields = ("origin_warehouse", "destination_warehouse")
    inlines = [TransferItemInline]
    fieldsets = (
        ("Bodegas", {"fields": ("origin_warehouse", "destination_warehouse")}),
        ("Detalle", {"fields": ("transfer_date", "notes")}),
    )

    @admin.display(description="artículos")
    def item_count(self, obj):
        return obj.items.count()

    excel_title = "Traslados entre bodegas"
    excel_row_source = staticmethod(
        lambda queryset: TransferItem.objects.filter(transfer__in=queryset).select_related(
            "transfer", "transfer__origin_warehouse", "transfer__destination_warehouse", "product", "product__brand",
        )
    )
    excel_columns = [
        ExcelColumn("date", "Fecha", lambda i: i.transfer.transfer_date, number_format="dd/mm/yyyy"),
        ExcelColumn("origin", "Bodega origen", lambda i: i.transfer.origin_warehouse.name),
        ExcelColumn("destination", "Bodega destino", lambda i: i.transfer.destination_warehouse.name),
        ExcelColumn("brand", "Marca", lambda i: i.product.brand.name),
        ExcelColumn("product", "Fragancia", lambda i: i.product.name),
        ExcelColumn("size", "Tamaño (ml)", lambda i: i.size, number_format="0"),
        ExcelColumn("quantity", "Cantidad", lambda i: i.quantity, number_format="#,##0", totals=True),
        ExcelColumn("notes", "Notas", lambda i: i.transfer.notes),
    ]
