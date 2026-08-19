from django.contrib import admin
from django.urls import path
from simple_history.admin import SimpleHistoryAdmin

from luxoud.admin_utils import ThousandsFormattedAdminMixin
from luxoud.excel_export import ExcelColumn, ExcelExportAdminMixin
from luxoud.excel_import import ExcelImportAdminMixin, ImportColumn, RowResult

from .models import Purchase, Supplier


def money(value):
    return f"${value:,.0f}".replace(",", ".")


def _text(value):
    return str(value).strip() if value not in (None, "") else ""


@admin.register(Supplier)
class SupplierAdmin(ThousandsFormattedAdminMixin, ExcelImportAdminMixin, admin.ModelAdmin):
    list_display = ("name", "contact_phone", "contact_email", "purchase_count")
    search_fields = ("name", "contact_phone", "contact_email")

    @admin.display(description="compras registradas")
    def purchase_count(self, obj):
        return obj.purchases.count()

    def get_urls(self):
        urls = [
            path("import-template/", self.admin_site.admin_view(self.import_template_view), name="purchases_supplier_import_template"),
            path("import/", self.admin_site.admin_view(self.import_upload_view), name="purchases_supplier_import"),
            path("import/confirm/", self.admin_site.admin_view(self.import_confirm_view), name="purchases_supplier_import_confirm"),
        ]
        return urls + super().get_urls()

    import_title = "Proveedores"
    import_columns = [
        ImportColumn("name", "Nombre", required=True),
        ImportColumn("contact_phone", "Teléfono"),
        ImportColumn("contact_email", "Correo"),
        ImportColumn("notes", "Notas"),
    ]

    def import_parse_row(self, request, row_number, cell_values, context):
        cell_values = list(cell_values) + [None] * (len(self.import_columns) - len(cell_values))
        name, phone, email, notes = cell_values[:4]
        name = _text(name)
        errors = []
        if not name:
            errors.append("El nombre es obligatorio.")
        existing = Supplier.objects.filter(name__iexact=name).first() if name else None
        cleaned = {
            "name": name,
            "contact_phone": _text(phone),
            "contact_email": _text(email),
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
        obj = Supplier.objects.filter(name__iexact=cleaned["name"]).first()
        created = obj is None
        obj = obj or Supplier(name=cleaned["name"])
        obj.name = cleaned["name"]
        obj.contact_phone = cleaned["contact_phone"]
        obj.contact_email = cleaned["contact_email"]
        obj.notes = cleaned["notes"]
        obj.save()
        return obj, created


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
