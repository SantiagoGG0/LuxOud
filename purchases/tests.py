from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from catalog.models import Brand, Product, ProductSize
from warehouses.models import Stock, Warehouse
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


class PurchaseAdminSmokeTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.admin_user = User.objects.create_superuser(username="admin", email="admin@example.com", password="pass1234")
        self.client.force_login(self.admin_user)

    def test_changelist_and_add_form_load(self):
        self.assertEqual(self.client.get(reverse("admin:purchases_purchase_changelist")).status_code, 200)
        self.assertEqual(self.client.get(reverse("admin:purchases_purchase_add")).status_code, 200)
