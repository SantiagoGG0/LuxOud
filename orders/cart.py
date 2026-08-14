from catalog.models import Product

CART_SESSION_KEY = "cart"


class Cart:
    """Server-side cart, stored in the Django session (no client-side state)."""

    def __init__(self, request):
        self.session = request.session
        cart = self.session.get(CART_SESSION_KEY)
        if cart is None:
            cart = self.session[CART_SESSION_KEY] = {}
        self.cart = cart

    @staticmethod
    def make_key(product_id, size):
        return f"{product_id}:{size}"

    def add(self, product, size, qty=1):
        key = self.make_key(product.id, size)
        if key in self.cart:
            self.cart[key]["qty"] += qty
        else:
            self.cart[key] = {"product_id": product.id, "size": size, "qty": qty}
        self._save()

    def update_qty(self, key, delta):
        if key in self.cart:
            self.cart[key]["qty"] = max(1, self.cart[key]["qty"] + delta)
            self._save()

    def remove(self, key):
        if key in self.cart:
            del self.cart[key]
            self._save()

    def clear(self):
        self.session[CART_SESSION_KEY] = {}
        self._save()

    def _save(self):
        self.session[CART_SESSION_KEY] = self.cart
        self.session.modified = True

    def lines(self):
        product_ids = [item["product_id"] for item in self.cart.values()]
        products = {p.id: p for p in Product.objects.filter(id__in=product_ids).select_related("brand").prefetch_related("size_prices")}
        result = []
        for key, item in self.cart.items():
            product = products.get(item["product_id"])
            if not product:
                continue
            unit_price = product.get_price(item["size"])
            result.append({
                "key": key,
                "product": product,
                "size": item["size"],
                "qty": item["qty"],
                "unit_price": unit_price,
                "line_total": unit_price * item["qty"],
            })
        return result

    def __len__(self):
        return sum(item["qty"] for item in self.cart.values())

    @property
    def is_empty(self):
        return len(self.cart) == 0

    @property
    def total(self):
        return sum(line["line_total"] for line in self.lines())
