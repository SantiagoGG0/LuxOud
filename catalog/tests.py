from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from warehouses.models import Stock, Warehouse

from .models import Brand, Product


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
