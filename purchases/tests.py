import io

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from openpyxl import Workbook

from catalog.models import Brand, Product, ProductSize
from warehouses.models import Stock, Warehouse
from .admin import SupplierAdmin
from .models import Purchase, Supplier


class PurchaseStockTests(TestCase):
    def setUp(self):
        self.brand = Brand.objects.create(name="Dior")
        self.product = Product.objects.create(brand=self.brand, name="Sauvage", gender="masculino")
        ProductSize.objects.create(product=self.product, size=100, sale_price=300000)
        self.warehouse = Warehouse.objects.create(name="Bodega A")
        self.supplier = Supplier.objects.create(name="Proveedor X")

    def test_purchase_adds_stock_to_its_warehouse(self):
        Purchase.objects.create(
            supplier=self.supplier, product=self.product, warehouse=self.warehouse,
            size=100, quantity=6, unit_cost=100000,
        )

        stock = Stock.objects.get(warehouse=self.warehouse, product=self.product, size=100)
        self.assertEqual(stock.quantity, 6)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 6)

    def test_editing_quantity_adjusts_stock_by_delta(self):
        purchase = Purchase.objects.create(
            supplier=self.supplier, product=self.product, warehouse=self.warehouse,
            size=100, quantity=6, unit_cost=100000,
        )
        purchase.quantity = 10
        purchase.save()

        stock = Stock.objects.get(warehouse=self.warehouse, product=self.product, size=100)
        self.assertEqual(stock.quantity, 10)

    def test_moving_purchase_to_another_warehouse_shifts_stock(self):
        purchase = Purchase.objects.create(
            supplier=self.supplier, product=self.product, warehouse=self.warehouse,
            size=100, quantity=6, unit_cost=100000,
        )
        other_warehouse = Warehouse.objects.create(name="Bodega B")
        purchase.warehouse = other_warehouse
        purchase.save()

        self.assertEqual(Stock.objects.get(warehouse=self.warehouse, product=self.product, size=100).quantity, 0)
        self.assertEqual(Stock.objects.get(warehouse=other_warehouse, product=self.product, size=100).quantity, 6)

    def test_deleting_purchase_reverts_stock(self):
        purchase = Purchase.objects.create(
            supplier=self.supplier, product=self.product, warehouse=self.warehouse,
            size=100, quantity=6, unit_cost=100000,
        )
        purchase.delete()

        stock = Stock.objects.get(warehouse=self.warehouse, product=self.product, size=100)
        self.assertEqual(stock.quantity, 0)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 0)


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


class SupplierExcelImportTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.admin_user = User.objects.create_superuser(username="admin", email="admin@example.com", password="pass1234")
        self.client.force_login(self.admin_user)
        self.admin_instance = SupplierAdmin(Supplier, admin_site=None)

    def _upload_and_confirm(self, rows):
        upload_file = _build_import_workbook(self.admin_instance, rows)
        preview = self.client.post(reverse("admin:purchases_supplier_import"), {"file": upload_file})
        self.assertEqual(preview.status_code, 200)
        response = self.client.post(reverse("admin:purchases_supplier_import_confirm"), {}, follow=True)
        return response, preview

    def test_import_creates_and_then_updates_supplier(self):
        rows = [{"name": "Proveedor X", "contact_phone": "3001234567", "contact_email": "x@example.com"}]
        response, preview = self._upload_and_confirm(rows)

        self.assertEqual(response.status_code, 200)
        self.assertContains(preview, "1 se creará")
        supplier = Supplier.objects.get(name="Proveedor X")
        self.assertEqual(supplier.contact_phone, "3001234567")

        rows[0]["contact_phone"] = "3009999999"
        self._upload_and_confirm(rows)

        self.assertEqual(Supplier.objects.filter(name="Proveedor X").count(), 1)
        supplier.refresh_from_db()
        self.assertEqual(supplier.contact_phone, "3009999999")

    def test_import_row_missing_name_is_not_committed(self):
        rows = [{"name": "", "contact_phone": "300"}]
        response, preview = self._upload_and_confirm(rows)

        self.assertEqual(response.status_code, 200)
        self.assertContains(preview, "1 con error")
        self.assertEqual(Supplier.objects.count(), 0)


class PurchaseAdminSmokeTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.admin_user = User.objects.create_superuser(username="admin", email="admin@example.com", password="pass1234")
        self.client.force_login(self.admin_user)

    def test_changelist_and_add_form_load(self):
        self.assertEqual(self.client.get(reverse("admin:purchases_purchase_changelist")).status_code, 200)
        self.assertEqual(self.client.get(reverse("admin:purchases_purchase_add")).status_code, 200)
