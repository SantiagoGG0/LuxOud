from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from catalog.models import Brand, Product, ProductSize
from warehouses.models import Stock, Warehouse
from warehouses.services import adjust_stock
from .models import Sale


class SaleStockTests(TestCase):
    def setUp(self):
        self.brand = Brand.objects.create(name="Dior")
        self.product = Product.objects.create(brand=self.brand, name="Sauvage", gender="masculino")
        ProductSize.objects.create(product=self.product, size=100, sale_price=300000)
        self.warehouse_a = Warehouse.objects.create(name="Bodega A")
        self.warehouse_b = Warehouse.objects.create(name="Bodega B")
        adjust_stock(self.warehouse_a.id, self.product.id, 100, 5)

    def test_sale_deducts_stock_from_its_warehouse(self):
        sale = Sale(product=self.product, warehouse=self.warehouse_a, size=100, quantity=2, unit_price=350000)
        sale.full_clean()
        sale.save()

        self.assertEqual(Stock.objects.get(warehouse=self.warehouse_a, product=self.product, size=100).quantity, 3)

    def test_sale_rejects_insufficient_stock_in_that_warehouse_even_if_another_has_it(self):
        adjust_stock(self.warehouse_b.id, self.product.id, 100, 50)

        sale = Sale(product=self.product, warehouse=self.warehouse_a, size=100, quantity=999, unit_price=350000)
        with self.assertRaises(ValidationError):
            sale.full_clean()

    def test_deleting_sale_restores_stock(self):
        sale = Sale.objects.create(product=self.product, warehouse=self.warehouse_a, size=100, quantity=2, unit_price=350000)
        sale.delete()

        self.assertEqual(Stock.objects.get(warehouse=self.warehouse_a, product=self.product, size=100).quantity, 5)


class SaleAdminSmokeTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.admin_user = User.objects.create_superuser(username="admin", email="admin@example.com", password="pass1234")
        self.client.force_login(self.admin_user)

    def test_changelist_and_add_form_load(self):
        self.assertEqual(self.client.get(reverse("admin:sales_sale_changelist")).status_code, 200)
        self.assertEqual(self.client.get(reverse("admin:sales_sale_add")).status_code, 200)
