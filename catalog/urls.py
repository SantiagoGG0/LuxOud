from django.urls import path

from . import views

app_name = "catalog"

urlpatterns = [
    path("", views.home, name="home"),
    path("catalogo/", views.catalog_view, name="catalog"),
    path("producto/<slug:slug>/", views.product_detail, name="product_detail"),
]
