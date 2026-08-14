from django.urls import path

from . import views

app_name = "orders"

urlpatterns = [
    path("carrito/agregar/", views.add_to_cart, name="add_to_cart"),
    path("carrito/actualizar/", views.update_cart_qty, name="update_cart_qty"),
    path("carrito/eliminar/", views.remove_cart_line, name="remove_cart_line"),
    path("carrito/checkout/", views.checkout_whatsapp, name="checkout_whatsapp"),
    path("carrito/api/agregar/", views.api_add_to_cart, name="api_add_to_cart"),
    path("carrito/api/actualizar/", views.api_update_cart_qty, name="api_update_cart_qty"),
    path("carrito/api/eliminar/", views.api_remove_cart_line, name="api_remove_cart_line"),
]
