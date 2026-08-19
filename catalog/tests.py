import io

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from openpyxl import Workbook

from warehouses.models import Stock, Warehouse

from .admin import ProductAdmin
from .models import Brand, Note, Product, ProductSize, ScentFamily


class StockInlineAdminTests(TestCase):
    """Las existencias ya no son una sección aparte del admin (warehouses.Stock
    dejó de tener su propio registro) — se cargan directamente en el
    formulario de la Fragancia. Esto verifica que ese inline realmente crea
    la fila de Stock y que el agregado Product.stock queda sincronizado."""

    def setUp(self):
        self.brand = Brand.objects.create(name="Dior")
        self.warehouse = Warehouse.objects.create(name="Bodega A")

        User = get_user_model()
        self.admin_user = User.objects.create_superuser(username="admin", email="admin@example.com", password="pass1234")
        self.client.force_login(self.admin_user)

    def test_creating_product_with_stock_inline_creates_stock_and_syncs_total(self):
        url = reverse("admin:catalog_product_add")
        data = {
            "brand": self.brand.pk,
            "name": "Sauvage",
            "slug": "",
            "gender": "masculino",
            "description": "",
            "projection": 60,
            "rating": "0",
            "accords-TOTAL_FORMS": "0",
            "accords-INITIAL_FORMS": "0",
            "accords-MIN_NUM_FORMS": "0",
            "accords-MAX_NUM_FORMS": "4",
            "size_prices-TOTAL_FORMS": "1",
            "size_prices-INITIAL_FORMS": "0",
            "size_prices-MIN_NUM_FORMS": "0",
            "size_prices-MAX_NUM_FORMS": "1000",
            "size_prices-0-size": "100",
            "size_prices-0-purchase_price": "90000",
            "size_prices-0-sale_price": "150000",
            "warehouse_stocks-TOTAL_FORMS": "1",
            "warehouse_stocks-INITIAL_FORMS": "0",
            "warehouse_stocks-MIN_NUM_FORMS": "0",
            "warehouse_stocks-MAX_NUM_FORMS": "1000",
            "warehouse_stocks-0-warehouse": self.warehouse.pk,
            "warehouse_stocks-0-size": "100",
            "warehouse_stocks-0-quantity": "12",
            "reviews-TOTAL_FORMS": "0",
            "reviews-INITIAL_FORMS": "0",
            "reviews-MIN_NUM_FORMS": "0",
            "reviews-MAX_NUM_FORMS": "1000",
            "_save": "Guardar",
        }
        response = self.client.post(url, data, follow=True)

        self.assertEqual(response.status_code, 200)
        product = Product.objects.get(name="Sauvage")
        stock = Stock.objects.get(product=product, warehouse=self.warehouse, size=100)
        self.assertEqual(stock.quantity, 12)
        product.refresh_from_db()
        self.assertEqual(product.stock, 12)


def _build_import_workbook(admin_instance, rows):
    """Arma un .xlsx con el mismo orden de columnas que
    `ProductAdmin.import_columns` + las columnas dinámicas de stock, para
    subirlo tal como lo generaría/esperaría la vista de importación. `rows`
    es una lista de dicts {column_key: value} — las columnas no
    mencionadas quedan vacías."""
    columns = list(admin_instance.import_columns) + list(admin_instance.import_template_extra_columns())
    wb = Workbook()
    ws = wb.active
    ws.append([c.label for c in columns])  # fila 1 (banner, se ignora al leer)
    ws.append([c.label for c in columns])  # fila 2 (encabezados, se ignora al leer)
    for row in rows:
        ws.append([row.get(c.key, "") for c in columns])
    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return SimpleUploadedFile("import.xlsx", buffer.read(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


class ProductExcelImportTests(TestCase):
    """Carga masiva de Fragancias desde Excel — la sección "Existencias" ya
    no existe aparte, y ahora tampoco hace falta cargar cada fragancia a
    mano: se sube un archivo con varias filas."""

    def setUp(self):
        self.brand = Brand.objects.create(name="Dior")
        self.family = ScentFamily.objects.create(name="Amaderado", icon_key="woody")
        self.note = Note.objects.create(name="Sándalo", category=self.family)
        self.warehouse = Warehouse.objects.create(name="Bodega A")

        User = get_user_model()
        self.admin_user = User.objects.create_superuser(username="admin", email="admin@example.com", password="pass1234")
        self.client.force_login(self.admin_user)
        self.admin_instance = ProductAdmin(Product, admin_site=None)

    def _upload_and_confirm(self, rows):
        upload_url = reverse("admin:catalog_product_import")
        upload_file = _build_import_workbook(self.admin_instance, rows)
        preview = self.client.post(upload_url, {"file": upload_file})
        self.assertEqual(preview.status_code, 200)
        confirm_url = reverse("admin:catalog_product_import_confirm")
        return self.client.post(confirm_url, {}, follow=True), preview

    def test_import_creates_product_with_size_notes_and_stock(self):
        rows = [{
            "marca": "Dior",
            "nombre": "Sauvage",
            "genero": "Masculino",
            "notas_fondo": "Sándalo",
            "acorde_1": "Amaderado",
            "precio_venta_100": 200000,
            "precio_compra_100": 120000,
            f"stock_{self.warehouse.pk}_100": 10,
        }]
        response, preview = self._upload_and_confirm(rows)

        self.assertEqual(response.status_code, 200)
        self.assertContains(preview, "1 se creará")
        product = Product.objects.get(brand=self.brand, name="Sauvage")
        self.assertEqual(product.gender, "masculino")
        self.assertEqual(list(product.notes_base.values_list("name", flat=True)), ["Sándalo"])
        self.assertEqual(product.accords.first().family, self.family)
        size = ProductSize.objects.get(product=product, size=100)
        self.assertEqual(size.sale_price, 200000)
        self.assertEqual(size.purchase_price, 120000)
        stock = Stock.objects.get(product=product, warehouse=self.warehouse, size=100)
        self.assertEqual(stock.quantity, 10)
        product.refresh_from_db()
        self.assertEqual(product.stock, 10)

    def test_import_updates_existing_product_instead_of_duplicating(self):
        rows = [{"marca": "Dior", "nombre": "Sauvage", "genero": "Masculino", "precio_venta_50": 100000}]
        self._upload_and_confirm(rows)
        self.assertEqual(Product.objects.filter(brand=self.brand, name="Sauvage").count(), 1)

        rows[0]["precio_venta_50"] = 130000
        self._upload_and_confirm(rows)

        self.assertEqual(Product.objects.filter(brand=self.brand, name="Sauvage").count(), 1)
        product = Product.objects.get(brand=self.brand, name="Sauvage")
        self.assertEqual(ProductSize.objects.get(product=product, size=50).sale_price, 130000)

    def test_import_row_with_unknown_note_is_not_committed(self):
        rows = [{"marca": "Dior", "nombre": "Fake", "genero": "Masculino", "notas_fondo": "NoExiste", "precio_venta_50": 90000}]
        response, preview = self._upload_and_confirm(rows)

        self.assertEqual(response.status_code, 200)
        self.assertContains(preview, "1 con error")
        self.assertFalse(Product.objects.filter(name="Fake").exists())
