from collections import defaultdict

from django.contrib import admin
from django.core.exceptions import ValidationError
from django.forms import BaseInlineFormSet
from django.urls import path
from simple_history.admin import SimpleHistoryAdmin

from luxoud.admin_utils import ThousandsFormattedAdminMixin
from luxoud.excel_export import ExcelColumn, ExcelExportAdminMixin
from luxoud.excel_import import ExcelImportAdminMixin, ImportColumn, RowResult, parse_bool

from .models import Stock, Transfer, TransferItem, Warehouse
from .services import available_for_transfer


def _text(value):
    return str(value).strip() if value not in (None, "") else ""


@admin.register(Warehouse)
class WarehouseAdmin(ExcelExportAdminMixin, ExcelImportAdminMixin, admin.ModelAdmin):
    # Las existencias ya no son una sección aparte del admin — se cargan
    # directamente en Fragancias (catalog.ProductAdmin → StockInline). Este
    # export de "Inventario por bodega" se queda aquí (antes vivía en un
    # StockAdmin propio) porque sigue siendo un reporte útil por bodega.
    list_display = ("name", "address", "is_main", "is_active", "stock_cells")
    list_filter = ("is_active",)
    search_fields = ("name", "address")

    @admin.display(description="celdas de existencia")
    def stock_cells(self, obj):
        return obj.stocks.count()

    def get_urls(self):
        urls = [
            path("import-template/", self.admin_site.admin_view(self.import_template_view), name="warehouses_warehouse_import_template"),
            path("import/", self.admin_site.admin_view(self.import_upload_view), name="warehouses_warehouse_import"),
            path("import/confirm/", self.admin_site.admin_view(self.import_confirm_view), name="warehouses_warehouse_import_confirm"),
        ]
        return urls + super().get_urls()

    import_title = "Bodegas"
    import_columns = [
        ImportColumn("name", "Nombre", required=True),
        ImportColumn("address", "Dirección"),
        ImportColumn("is_main", "Es principal (Sí/No)", help_text="Sí/No. Se usa como bodega por defecto para compras/ventas nuevas."),
        ImportColumn("is_active", "Activa (Sí/No)", help_text="Sí/No — vacío se toma como Sí."),
        ImportColumn("notes", "Notas"),
    ]

    def import_parse_row(self, request, row_number, cell_values, context):
        cell_values = list(cell_values) + [None] * (len(self.import_columns) - len(cell_values))
        name, address, is_main, is_active, notes = cell_values[:5]
        name = _text(name)
        errors = []
        if not name:
            errors.append("El nombre es obligatorio.")
        existing = Warehouse.objects.filter(name__iexact=name).first() if name else None
        cleaned = {
            "name": name,
            "address": _text(address),
            "is_main": parse_bool(is_main, default=False),
            "is_active": parse_bool(is_active, default=True),
            "notes": _text(notes),
        }
        return RowResult(
            row_number=row_number,
            natural_key=name or f"(fila {row_number})",
            action="update" if existing else "create",
            cleaned=cleaned if not errors else None,
            errors=errors,
        )

    def import_commit_row(self, request, cleaned):
        obj = Warehouse.objects.filter(name__iexact=cleaned["name"]).first()
        created = obj is None
        obj = obj or Warehouse(name=cleaned["name"])
        obj.name = cleaned["name"]
        obj.address = cleaned["address"]
        obj.is_main = cleaned["is_main"]
        obj.is_active = cleaned["is_active"]
        obj.notes = cleaned["notes"]
        obj.save()
        return obj, created

    excel_title = "Inventario por bodega"
    excel_row_source = staticmethod(
        lambda queryset: Stock.objects.filter(warehouse__in=queryset).select_related("warehouse", "product", "product__brand")
    )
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


class TransferItemFormSet(BaseInlineFormSet):
    """Valida el traslado completo, no solo fila por fila: si dos o más
    filas sacan del mismo (producto, tamaño) de la bodega de origen, cada
    una puede parecer válida por separado (todas se comparan contra el
    mismo stock aún no descontado) aunque su suma exceda lo disponible.
    Sin esto, el exceso solo se detecta al guardar, cuando `adjust_stock`
    deja el stock en negativo y salta el CHECK constraint de la base de
    datos en vez de un error de formulario."""

    def clean(self):
        super().clean()
        if any(self.errors):
            return
        origin_warehouse_id = self.instance.origin_warehouse_id
        if not origin_warehouse_id:
            return

        requested = defaultdict(int)
        contributors = defaultdict(int)
        for form in self.forms:
            if not form.cleaned_data or form.cleaned_data.get("DELETE"):
                continue
            product = form.cleaned_data.get("product")
            size = form.cleaned_data.get("size")
            quantity = form.cleaned_data.get("quantity")
            if not product or not size or not quantity:
                continue
            key = (product.pk, size)
            requested[key] += quantity
            contributors[key] += 1

        for (product_id, size), total in requested.items():
            if contributors[(product_id, size)] < 2:
                continue
            already_deducted = sum(
                form.instance.quantity
                for form in self.forms
                if form.instance.pk and form.instance.product_id == product_id and form.instance.size == size
            )
            available = available_for_transfer(origin_warehouse_id, product_id, size, already_deducted)
            if total > available:
                from catalog.models import Product

                product_name = Product.objects.filter(pk=product_id).first() or product_id
                raise ValidationError(
                    f"Las filas de {product_name} ({size}ml) suman {total} unidades, "
                    f"pero solo hay {available} disponibles en la bodega de origen."
                )


class TransferItemInline(ThousandsFormattedAdminMixin, admin.TabularInline):
    model = TransferItem
    formset = TransferItemFormSet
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

    class Media:
        js = ("js/admin-smart-forms.js",)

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
