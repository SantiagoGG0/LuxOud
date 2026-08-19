import io

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from openpyxl import Workbook

from catalog.models import Brand, Product, ProductSize
from .admin import WarehouseAdmin
from .models import Stock, Transfer, TransferItem, Warehouse
from .services import adjust_stock


class AdjustStockTests(TestCase):
    def setUp(self):
        self.brand = Brand.objects.create(name="Dior")
        self.product = Product.objects.create(brand=self.brand, name="Sauvage", gender="masculino")
        ProductSize.objects.create(product=self.product, size=100, sale_price=300000)
        self.warehouse = Warehouse.objects.create(name="Bodega A")

    def test_adjust_stock_creates_cell_and_syncs_product(self):
        adjust_stock(self.warehouse.id, self.product.id, 100, 5)

        stock = Stock.objects.get(warehouse=self.warehouse, product=self.product, size=100)
        self.assertEqual(stock.quantity, 5)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 5)

    def test_adjust_stock_aggregates_across_warehouses(self):
        other_warehouse = Warehouse.objects.create(name="Bodega B")
        adjust_stock(self.warehouse.id, self.product.id, 100, 5)
        adjust_stock(other_warehouse.id, self.product.id, 100, 3)

        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 8)

    def test_adjust_stock_negative_delta_decrements(self):
        adjust_stock(self.warehouse.id, self.product.id, 100, 5)
        adjust_stock(self.warehouse.id, self.product.id, 100, -2)

        stock = Stock.objects.get(warehouse=self.warehouse, product=self.product, size=100)
        self.assertEqual(stock.quantity, 3)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 3)


class TransferTests(TestCase):
    def setUp(self):
        self.brand = Brand.objects.create(name="Dior")
        self.product = Product.objects.create(brand=self.brand, name="Sauvage", gender="masculino")
        ProductSize.objects.create(product=self.product, size=100, sale_price=300000)
        self.origin = Warehouse.objects.create(name="Bodega A")
        self.destination = Warehouse.objects.create(name="Bodega B")
        adjust_stock(self.origin.id, self.product.id, 100, 10)

    def test_transfer_item_moves_stock_between_warehouses(self):
        transfer = Transfer.objects.create(origin_warehouse=self.origin, destination_warehouse=self.destination)
        item = TransferItem(transfer=transfer, product=self.product, size=100, quantity=4)
        item.full_clean()
        item.save()

        origin_stock = Stock.objects.get(warehouse=self.origin, product=self.product, size=100)
        destination_stock = Stock.objects.get(warehouse=self.destination, product=self.product, size=100)
        self.assertEqual(origin_stock.quantity, 6)
        self.assertEqual(destination_stock.quantity, 4)

        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 10, "el total agregado no debe cambiar por un traslado interno")

    def test_transfer_item_rejects_insufficient_origin_stock(self):
        transfer = Transfer.objects.create(origin_warehouse=self.origin, destination_warehouse=self.destination)
        item = TransferItem(transfer=transfer, product=self.product, size=100, quantity=999)
        with self.assertRaises(ValidationError):
            item.full_clean()

    def test_transfer_item_delete_reverts_stock(self):
        transfer = Transfer.objects.create(origin_warehouse=self.origin, destination_warehouse=self.destination)
        item = TransferItem.objects.create(transfer=transfer, product=self.product, size=100, quantity=4)
        item.delete()

        origin_stock = Stock.objects.get(warehouse=self.origin, product=self.product, size=100)
        destination_stock = Stock.objects.get(warehouse=self.destination, product=self.product, size=100)
        self.assertEqual(origin_stock.quantity, 10)
        self.assertEqual(destination_stock.quantity, 0)

    def test_transfer_rejects_same_origin_and_destination(self):
        transfer = Transfer(origin_warehouse=self.origin, destination_warehouse=self.origin)
        with self.assertRaises(ValidationError):
            transfer.full_clean()


class ExcelExportAdminFlowTests(TestCase):
    """Verifica el flujo completo de la acción del admin: primero muestra la
    página con checkboxes de columnas, y al confirmar entrega un .xlsx."""

    def setUp(self):
        self.brand = Brand.objects.create(name="Dior")
        self.product = Product.objects.create(brand=self.brand, name="Sauvage", gender="masculino")
        ProductSize.objects.create(product=self.product, size=100, sale_price=300000)
        self.warehouse = Warehouse.objects.create(name="Bodega A")
        self.stock = Stock.objects.create(warehouse=self.warehouse, product=self.product, size=100, quantity=5)

        User = get_user_model()
        self.admin_user = User.objects.create_superuser(username="admin", email="admin@example.com", password="pass1234")
        self.client.force_login(self.admin_user)

    def test_export_action_shows_intermediate_column_picker(self):
        url = reverse("admin:warehouses_warehouse_changelist")
        response = self.client.post(url, {"action": "export_excel", "_selected_action": [self.warehouse.pk]})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'name="columns"')
        self.assertContains(response, "Cantidad")

    def test_export_action_confirm_returns_xlsx(self):
        url = reverse("admin:warehouses_warehouse_changelist")
        response = self.client.post(url, {
            "action": "export_excel",
            "_selected_action": [self.warehouse.pk],
            "apply": "1",
            "columns": ["warehouse", "product", "quantity"],
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        self.assertTrue(response["Content-Disposition"].startswith("attachment;"))
        self.assertGreater(len(response.content), 0)


class TransferAdminTests(TestCase):
    def setUp(self):
        self.brand = Brand.objects.create(name="Dior")
        self.product = Product.objects.create(brand=self.brand, name="Sauvage", gender="masculino")
        ProductSize.objects.create(product=self.product, size=100, sale_price=300000)
        self.origin = Warehouse.objects.create(name="Bodega A")
        self.destination = Warehouse.objects.create(name="Bodega B")
        adjust_stock(self.origin.id, self.product.id, 100, 10)

        User = get_user_model()
        self.admin_user = User.objects.create_superuser(username="admin", email="admin@example.com", password="pass1234")
        self.client.force_login(self.admin_user)

    def test_changelist_and_add_form_load(self):
        self.assertEqual(self.client.get(reverse("admin:warehouses_transfer_changelist")).status_code, 200)
        self.assertEqual(self.client.get(reverse("admin:warehouses_transfer_add")).status_code, 200)

    def test_creating_transfer_with_inline_item_via_admin_moves_stock(self):
        url = reverse("admin:warehouses_transfer_add")
        data = {
            "origin_warehouse": self.origin.pk,
            "destination_warehouse": self.destination.pk,
            "transfer_date": "2026-07-27",
            "notes": "",
            "items-TOTAL_FORMS": "1",
            "items-INITIAL_FORMS": "0",
            "items-MIN_NUM_FORMS": "0",
            "items-MAX_NUM_FORMS": "1000",
            "items-0-product": self.product.pk,
            "items-0-size": "100",
            "items-0-quantity": "4",
            "_save": "Guardar",
        }
        response = self.client.post(url, data, follow=True)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(Transfer.objects.count(), 1)
        self.assertEqual(TransferItem.objects.count(), 1)
        self.assertEqual(Stock.objects.get(warehouse=self.origin, product=self.product, size=100).quantity, 6)
        self.assertEqual(Stock.objects.get(warehouse=self.destination, product=self.product, size=100).quantity, 4)

    def test_creating_transfer_with_single_row_over_stock_via_admin_rejects_cleanly(self):
        # Exact real-world path from the bug report: a brand new Transfer and
        # its single item posted together in one request. At the point the
        # item's clean() runs, the parent Transfer is validated but not yet
        # saved (no pk), so a naive `if self.transfer_id` guard would skip
        # validation entirely and let adjust_stock() drive Stock negative,
        # tripping the DB's CHECK constraint as an unhandled IntegrityError.
        url = reverse("admin:warehouses_transfer_add")
        data = {
            "origin_warehouse": self.origin.pk,
            "destination_warehouse": self.destination.pk,
            "transfer_date": "2026-07-27",
            "notes": "",
            "items-TOTAL_FORMS": "1",
            "items-INITIAL_FORMS": "0",
            "items-MIN_NUM_FORMS": "0",
            "items-MAX_NUM_FORMS": "1000",
            "items-0-product": self.product.pk,
            "items-0-size": "100",
            "items-0-quantity": "999",
            "_save": "Guardar",
        }
        response = self.client.post(url, data)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(Transfer.objects.count(), 0)
        self.assertEqual(TransferItem.objects.count(), 0)
        self.assertEqual(Stock.objects.get(warehouse=self.origin, product=self.product, size=100).quantity, 10)

    def test_transfer_rejects_rows_that_individually_fit_but_together_overdraw(self):
        # Origin has 10 units; two rows of 6 each individually look valid
        # against the not-yet-saved stock, but together they ask for 12.
        url = reverse("admin:warehouses_transfer_add")
        data = {
            "origin_warehouse": self.origin.pk,
            "destination_warehouse": self.destination.pk,
            "transfer_date": "2026-07-27",
            "notes": "",
            "items-TOTAL_FORMS": "2",
            "items-INITIAL_FORMS": "0",
            "items-MIN_NUM_FORMS": "0",
            "items-MAX_NUM_FORMS": "1000",
            "items-0-product": self.product.pk,
            "items-0-size": "100",
            "items-0-quantity": "6",
            "items-1-product": self.product.pk,
            "items-1-size": "100",
            "items-1-quantity": "6",
            "_save": "Guardar",
        }
        response = self.client.post(url, data)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(Transfer.objects.count(), 0)
        self.assertEqual(TransferItem.objects.count(), 0)
        self.assertEqual(Stock.objects.get(warehouse=self.origin, product=self.product, size=100).quantity, 10)


def _build_import_workbook(admin_instance, rows):
    columns = list(admin_instance.import_columns) + list(admin_instance.import_template_extra_columns())
    wb = Workbook()
    ws = wb.active
    ws.append([c.label for c in columns])
    ws.append([c.label for c in columns])
    for row in rows:
        ws.append([row.get(c.key, "") for c in columns])
    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return SimpleUploadedFile("import.xlsx", buffer.read(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


class WarehouseExcelImportTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.admin_user = User.objects.create_superuser(username="admin", email="admin@example.com", password="pass1234")
        self.client.force_login(self.admin_user)
        self.admin_instance = WarehouseAdmin(Warehouse, admin_site=None)

    def _upload_and_confirm(self, rows):
        upload_file = _build_import_workbook(self.admin_instance, rows)
        preview = self.client.post(reverse("admin:warehouses_warehouse_import"), {"file": upload_file})
        self.assertEqual(preview.status_code, 200)
        response = self.client.post(reverse("admin:warehouses_warehouse_import_confirm"), {}, follow=True)
        return response, preview

    def test_import_creates_and_then_updates_warehouse(self):
        rows = [{"name": "Bodega Norte", "address": "Calle 1", "is_active": "Si"}]
        response, preview = self._upload_and_confirm(rows)

        self.assertEqual(response.status_code, 200)
        self.assertContains(preview, "1 se creará")
        warehouse = Warehouse.objects.get(name="Bodega Norte")
        self.assertTrue(warehouse.is_active)

        rows[0]["is_active"] = "No"
        self._upload_and_confirm(rows)

        self.assertEqual(Warehouse.objects.filter(name="Bodega Norte").count(), 1)
        warehouse.refresh_from_db()
        self.assertFalse(warehouse.is_active)

    def test_import_row_missing_name_is_not_committed(self):
        # La migración 0002 ya siembra una bodega "Bodega Principal" por
        # defecto — se compara contra el conteo inicial, no contra 0.
        baseline = Warehouse.objects.count()
        rows = [{"name": "", "address": "Sin nombre"}]
        response, preview = self._upload_and_confirm(rows)

        self.assertEqual(response.status_code, 200)
        self.assertContains(preview, "1 con error")
        self.assertEqual(Warehouse.objects.count(), baseline)
