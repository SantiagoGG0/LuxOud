from django import forms
from django.contrib import admin
from django.http import JsonResponse
from django.urls import path
from django.utils.html import format_html
from simple_history.admin import SimpleHistoryAdmin

from luxoud.admin_utils import ThousandsFormattedAdminMixin
from warehouses.models import Stock

from .models import Brand, Note, Product, ProductAccord, ProductSize, Review, ScentFamily


def money(value):
    return f"${value:,.0f}".replace(",", ".")


class ReviewInline(ThousandsFormattedAdminMixin, admin.TabularInline):
    model = Review
    extra = 0
    fields = ("name", "rating", "comment", "created_at")
    readonly_fields = ("created_at",)


class ProductSizeInline(ThousandsFormattedAdminMixin, admin.TabularInline):
    model = ProductSize
    extra = 1
    fields = ("size", "purchase_price", "sale_price")


class StockInline(ThousandsFormattedAdminMixin, admin.TabularInline):
    """Existencias por bodega de esta fragancia — vive aquí en vez de en una
    sección aparte de 'Existencias': la fragancia se carga con su stock
    directamente. `Stock.save()` sigue siendo quien resincroniza el
    agregado `Product.stock` (warehouses/models.py), así que esto es solo
    una reubicación de dónde se edita, no un cambio de dónde vive el dato."""

    model = Stock
    extra = 1
    fields = ("warehouse", "size", "quantity")
    autocomplete_fields = ("warehouse",)
    verbose_name = "existencia"
    verbose_name_plural = "Existencias por bodega"


class ProductAccordInline(admin.TabularInline):
    model = ProductAccord
    extra = 0
    max_num = 4
    fields = ("family", "order")
    autocomplete_fields = ("family",)
    verbose_name = "familia del acorde"
    verbose_name_plural = "Acorde (hasta 4 familias, reparto igual entre las usadas)"


class ScentFamilyForm(forms.ModelForm):
    class Meta:
        model = ScentFamily
        fields = "__all__"
        widgets = {"color": forms.TextInput(attrs={"type": "color"})}


@admin.register(ScentFamily)
class ScentFamilyAdmin(admin.ModelAdmin):
    form = ScentFamilyForm
    list_display = ("name", "icon_key", "color_swatch", "intensity", "blurb", "note_count", "order")
    search_fields = ("name",)
    ordering = ("order", "name")

    @admin.display(description="color")
    def color_swatch(self, obj):
        return format_html(
            '<span style="display:inline-block;width:16px;height:16px;border-radius:50%;'
            'background:{};border:1px solid #0002;vertical-align:middle;margin-right:6px"></span>{}',
            obj.color, obj.color,
        )

    @admin.display(description="notas asignadas")
    def note_count(self, obj):
        return obj.notes.count()


@admin.register(Brand)
class BrandAdmin(SimpleHistoryAdmin):
    list_display = ("name", "product_count", "order")
    search_fields = ("name",)
    prepopulated_fields = {"slug": ("name",)}
    ordering = ("order", "name")


@admin.register(Note)
class NoteAdmin(admin.ModelAdmin):
    list_display = ("name", "category")
    list_filter = ("category",)
    search_fields = ("name", "category__name")
    autocomplete_fields = ("category",)


@admin.register(Product)
class ProductAdmin(ThousandsFormattedAdminMixin, SimpleHistoryAdmin):
    list_display = ("name", "brand", "gender", "country", "concentration", "price_range_display", "stock", "stock_tone_display", "is_bestseller", "is_new", "rating", "reviews_count")
    list_filter = ("brand", "gender", "country", "concentration", "is_bestseller", "is_new")
    search_fields = ("name", "brand__name")
    autocomplete_fields = ("brand",)
    filter_horizontal = ("notes_top", "notes_heart", "notes_base")
    prepopulated_fields = {"slug": ("name",)}
    readonly_fields = ("stock",)
    inlines = [ProductAccordInline, ProductSizeInline, StockInline, ReviewInline]
    fieldsets = (
        ("Información general", {"fields": ("brand", "name", "slug", "gender", "description")}),
        ("Detalles del perfume", {"fields": ("country", "concentration", "volume_ml", "longevity", "release_year", "profile")}),
        (
            "Cómo se usa y se percibe",
            {
                "fields": ("projection", "moment", "climate", "occasion"),
                "description": "La proyección (0-100) es el único número real de las gráficas del sitio — el acorde se reparte siempre en partes iguales entre las familias elegidas abajo, con el color que cada una tenga configurado.",
            },
        ),
        (
            "Inventario",
            {
                "fields": ("stock",),
                "description": "El precio de compra y de venta de cada tamaño (ml) se administra abajo, en \"Tamaños y precios\". "
                "Las existencias por bodega se cargan en \"Existencias por bodega\" — este total se recalcula solo a partir de esas filas.",
            },
        ),
        ("Destacados", {"fields": ("is_bestseller", "is_new", "rating")}),
        ("Notas olfativas", {"fields": ("notes_top", "notes_heart", "notes_base")}),
        ("Fotos", {"fields": ("main_image", "alt_image_1", "alt_image_2")}),
    )

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related("size_prices")

    def get_search_results(self, request, queryset, search_term):
        queryset, use_distinct = super().get_search_results(request, queryset, search_term)
        # Filtro opcional: Compras/Ventas/Traslados mandan `warehouse_id` en
        # el autocomplete de Fragancia (ver static/js/admin-smart-forms.js)
        # para no ofrecer perfumes sin existencias en la bodega elegida.
        # Nadie más manda ese parámetro, así que este filtro no afecta
        # ningún otro uso del autocomplete de Producto.
        warehouse_id = request.GET.get("warehouse_id")
        if warehouse_id and warehouse_id.isdigit():
            queryset = queryset.filter(warehouse_stocks__warehouse_id=warehouse_id, warehouse_stocks__quantity__gt=0)
            use_distinct = True
        return queryset, use_distinct

    def get_urls(self):
        urls = [
            path("product-info/", self.admin_site.admin_view(self.product_info_view), name="catalog_product_info"),
        ]
        return urls + super().get_urls()

    def product_info_view(self, request):
        """Tamaños definidos para un producto (con sus precios de compra/
        venta ya cargados en Fragancias → Tamaños y precios) y, si se manda
        `warehouse_id`, cuánto hay disponible de cada tamaño en esa bodega.
        Alimenta el autorrelleno de Compras/Ventas/Traslados — una sola
        fuente para no repetir esta consulta en tres endpoints distintos."""
        product_id = request.GET.get("product_id")
        warehouse_id = request.GET.get("warehouse_id")
        if not product_id or not product_id.isdigit():
            return JsonResponse({"sizes": []})

        size_prices = ProductSize.objects.filter(product_id=product_id).order_by("size")
        stock_by_size = {}
        if warehouse_id and warehouse_id.isdigit():
            from warehouses.models import Stock

            stock_by_size = dict(
                Stock.objects.filter(product_id=product_id, warehouse_id=warehouse_id).values_list("size", "quantity")
            )

        sizes = [
            {
                "size": sp.size,
                "purchase_price": sp.purchase_price,
                "sale_price": sp.sale_price,
                **({"available": stock_by_size.get(sp.size, 0)} if warehouse_id and warehouse_id.isdigit() else {}),
            }
            for sp in size_prices
        ]
        return JsonResponse({"sizes": sizes})

    @admin.display(description="disponibilidad")
    def stock_tone_display(self, obj):
        return {"ok": "En stock", "low": "Últimas unidades", "out": "Agotado"}[obj.stock_tone]

    @admin.display(description="precios por tamaño")
    def price_range_display(self, obj):
        sizes = obj.size_prices.all()
        if not sizes:
            return "—"
        return " · ".join(f"{sp.size}ml: venta {money(sp.sale_price)} · costo {money(sp.purchase_price)}" for sp in sizes)


@admin.register(Review)
class ReviewAdmin(ThousandsFormattedAdminMixin, admin.ModelAdmin):
    list_display = ("product", "name", "rating", "created_at")
    list_filter = ("rating", "created_at")
    search_fields = ("name", "comment", "product__name")
    autocomplete_fields = ("product",)
