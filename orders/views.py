from urllib.parse import quote

from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.template.loader import render_to_string
from django.urls import reverse
from django.views.decorators.http import require_POST

from catalog.models import Product
from catalog.templatetags.catalog_extras import cop
from siteconfig.models import SiteSettings

from .cart import Cart
from .models import Order, OrderItem


def _safe_next(request):
    next_url = request.POST.get("next") or request.META.get("HTTP_REFERER")
    if next_url and next_url.startswith("/"):
        return next_url
    return reverse("catalog:home")


def _cart_payload(request, message=""):
    cart = Cart(request)
    html = render_to_string("includes/cart_drawer_body.html", {"cart": cart}, request=request)
    return {"count": len(cart), "subtotal": cop(cart.total), "html": html, "message": message}


@require_POST
def add_to_cart(request):
    product = get_object_or_404(Product, id=request.POST.get("product_id"))
    size = int(request.POST.get("size") or product.min_size)
    qty = max(1, int(request.POST.get("qty") or 1))

    if product.stock == 0:
        messages.error(request, "Ese producto está agotado.")
    else:
        Cart(request).add(product, size, qty)
        messages.success(request, "Añadido al carrito")

    return redirect(_safe_next(request))


@require_POST
def update_cart_qty(request):
    cart = Cart(request)
    key = request.POST.get("key")
    delta = int(request.POST.get("delta", 0))
    cart.update_qty(key, delta)
    return redirect(_safe_next(request))


@require_POST
def remove_cart_line(request):
    cart = Cart(request)
    cart.remove(request.POST.get("key"))
    return redirect(_safe_next(request))


@require_POST
def checkout_whatsapp(request):
    cart = Cart(request)
    lines = cart.lines()

    if not lines:
        messages.error(request, "Tu carrito está vacío.")
        return redirect(_safe_next(request))

    order = Order.objects.create(session_key=request.session.session_key or "", total=cart.total)
    message_lines = []
    for line in lines:
        product = line["product"]
        OrderItem.objects.create(
            order=order,
            product=product,
            brand_name=product.brand.name,
            product_name=product.name,
            size=line["size"],
            qty=line["qty"],
            unit_price=line["unit_price"],
        )
        message_lines.append(
            f"• {product.brand.name} – {product.name} ({line['size']}ml) x{line['qty']} — "
            f"${line['line_total']:,.0f}".replace(",", ".")
        )

    total_label = f"${cart.total:,.0f}".replace(",", ".")
    message = (
        "Hola LUX OUD, quiero confirmar este pedido:\n\n"
        + "\n".join(message_lines)
        + f"\n\nTotal: {total_label}\n\n¿Me ayudan a coordinar el pago y el envío?"
    )

    whatsapp_number = SiteSettings.load().whatsapp_digits
    cart.clear()
    return redirect(f"https://wa.me/{whatsapp_number}?text={quote(message)}")


# --- Endpoints JSON (panel de carrito sin recargar la página) ---

@require_POST
def api_add_to_cart(request):
    product = get_object_or_404(Product, id=request.POST.get("product_id"))
    size = int(request.POST.get("size") or product.min_size)
    qty = max(1, int(request.POST.get("qty") or 1))

    if product.stock == 0:
        return JsonResponse({"error": "Ese producto está agotado."}, status=400)

    Cart(request).add(product, size, qty)
    return JsonResponse(_cart_payload(request, message="Añadido al carrito"))


@require_POST
def api_update_cart_qty(request):
    cart = Cart(request)
    cart.update_qty(request.POST.get("key"), int(request.POST.get("delta", 0)))
    return JsonResponse(_cart_payload(request))


@require_POST
def api_remove_cart_line(request):
    cart = Cart(request)
    cart.remove(request.POST.get("key"))
    return JsonResponse(_cart_payload(request, message="Producto quitado del carrito"))
