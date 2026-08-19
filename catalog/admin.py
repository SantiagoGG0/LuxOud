from django import forms
from django.contrib import admin
from django.http import JsonResponse
from django.urls import path
from django.utils.html import format_html
from simple_history.admin import SimpleHistoryAdmin

from luxoud.admin_utils import ThousandsFormattedAdminMixin
from luxoud.excel_import import ExcelImportAdminMixin, ImportColumn, RowResult, download_image, match_choice, parse_bool
from warehouses.models import Stock, Warehouse

from .models import (
    CLIMATE_CHOICES,
    CONCENTRATION_CHOICES,
    GENDER_CHOICES,
    MOMENT_CHOICES,
    OCCASION_CHOICES,
    Brand,
    Note,
    Product,
    ProductAccord,
    ProductSize,
    Review,
    ScentFamily,
)


def money(value):
    return f"${value:,.0f}".replace(",", ".")


def _text(value):
    return str(value).strip() if value not in (None, "") else ""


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
class ProductAdmin(ThousandsFormattedAdminMixin, ExcelImportAdminMixin, SimpleHistoryAdmin):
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
            path("import-template/", self.admin_site.admin_view(self.import_template_view), name="catalog_product_import_template"),
            path("import/", self.admin_site.admin_view(self.import_upload_view), name="catalog_product_import"),
            path("import/confirm/", self.admin_site.admin_view(self.import_confirm_view), name="catalog_product_import_confirm"),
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

    # ------------------------------------------------------------------
    # Carga masiva desde Excel
    # ------------------------------------------------------------------

    import_title = "Fragancias"
    import_columns = [
        ImportColumn("marca", "Marca", required=True, help_text="Si no existe, se crea sola."),
        ImportColumn(
            "nombre", "Nombre", required=True,
            help_text="Si ya subiste esta misma marca+nombre en otra fila (de este archivo o ya existente), "
            "no se duplica: esta fila se agrega como otra presentación (otro tamaño) de esa misma fragancia.",
        ),
        ImportColumn(
            "tamano_ml", "Tamaño (ml)", required=True,
            help_text="Una fila = una presentación. Para una fragancia con varios tamaños (ej. 50ml y 100ml), "
            "repite la fila con la misma marca+nombre y cambia el tamaño y el precio en cada una.",
        ),
        ImportColumn("precio_venta", "Precio de venta (COP)", required=True),
        ImportColumn("precio_compra", "Precio de compra (COP)", help_text="Vacío = 0."),
        ImportColumn("genero", "Género", required=True, help_text="Masculino, Femenino o Unisex."),
        ImportColumn("pais", "País"),
        ImportColumn("concentracion", "Concentración", help_text="Extrait de Parfum, Eau de Parfum, Eau de Toilette, Eau de Cologne o Eau Fraiche."),
        ImportColumn("ml_referencia", "ML de referencia (informativo)", help_text="Dato de ficha técnica, no crea una presentación."),
        ImportColumn("duracion", "Duración aproximada", help_text="Ej: 6-8 horas"),
        ImportColumn("anio", "Año"),
        ImportColumn("perfil", "Perfil", help_text="Ej: Amaderado especiado"),
        ImportColumn("descripcion", "Descripción"),
        ImportColumn("proyeccion", "Proyección (0-100)"),
        ImportColumn("momento", "Momento", help_text="Día o Noche."),
        ImportColumn("clima", "Clima", help_text="Cálido o Frío."),
        ImportColumn("ocasion", "Ocasión", help_text="Diario, Cita o Evento."),
        ImportColumn("mas_vendido", "Más vendido (Sí/No)"),
        ImportColumn("nuevo", "Nuevo (Sí/No)"),
        ImportColumn("calificacion", "Calificación"),
        ImportColumn("notas_salida", "Notas de salida", help_text="Nombres separados por coma. Deben existir ya en Notas olfativas."),
        ImportColumn("notas_corazon", "Notas de corazón", help_text="Nombres separados por coma. Deben existir ya en Notas olfativas."),
        ImportColumn("notas_fondo", "Notas de fondo", help_text="Nombres separados por coma. Deben existir ya en Notas olfativas."),
        ImportColumn("acorde_1", "Acorde 1", help_text="Nombre de una familia olfativa ya existente."),
        ImportColumn("acorde_2", "Acorde 2"),
        ImportColumn("acorde_3", "Acorde 3"),
        ImportColumn("acorde_4", "Acorde 4"),
        ImportColumn("foto_principal", "Foto principal (enlace)", help_text="Enlace directo a la imagen (http/https). Opcional."),
        ImportColumn("foto_angulo_2", "Foto — ángulo 2 (enlace)"),
        ImportColumn("foto_angulo_3", "Foto — ángulo 3 (enlace)"),
    ]

    def import_template_extra_columns(self):
        return [
            ImportColumn(
                f"stock_{warehouse.pk}", f"Stock — {warehouse.name}",
                help_text="Cantidad inicial de ESTA presentación (el tamaño de esta fila) en esta bodega. Vacío = no se toca.",
            )
            for warehouse in Warehouse.objects.filter(is_active=True).order_by("name")
        ]

    def import_help_sheets(self):
        return {
            "Marcas": list(Brand.objects.order_by("name").values_list("name", flat=True)),
            "Notas": list(Note.objects.order_by("name").values_list("name", flat=True)),
            "Familias olfativas": list(ScentFamily.objects.order_by("name").values_list("name", flat=True)),
            "Bodegas activas": list(Warehouse.objects.filter(is_active=True).order_by("name").values_list("name", flat=True)),
        }

    def import_parse_row(self, request, row_number, cell_values, context):
        columns = list(self.import_columns) + list(self.import_template_extra_columns())
        cell_values = list(cell_values) + [None] * (len(columns) - len(cell_values))
        raw = dict(zip((c.key for c in columns), cell_values))
        errors = []

        brand_name = _text(raw["marca"])
        name = _text(raw["nombre"])
        if not brand_name:
            errors.append("La marca es obligatoria.")
        if not name:
            errors.append("El nombre es obligatorio.")

        size = None
        if raw["tamano_ml"] in (None, ""):
            errors.append("El tamaño (ml) es obligatorio.")
        else:
            try:
                size = int(raw["tamano_ml"])
                if size <= 0:
                    errors.append("El tamaño (ml) debe ser mayor a 0.")
                    size = None
            except (TypeError, ValueError):
                errors.append("El tamaño (ml) debe ser un número entero.")

        natural_key = f"{brand_name} — {name}" if not (brand_name and name) else f"{brand_name} — {name} ({raw['tamano_ml'] or '?'}ml)"

        gender = match_choice(raw["genero"], GENDER_CHOICES)
        if not gender:
            errors.append(f"Género inválido: '{raw['genero']}'. Debe ser Masculino, Femenino o Unisex.")

        def _optional_choice(key, choices, label):
            if not _text(raw[key]):
                return ""
            matched = match_choice(raw[key], choices)
            if not matched:
                errors.append(f"{label} inválido: '{raw[key]}'.")
            return matched or ""

        concentration = _optional_choice("concentracion", CONCENTRATION_CHOICES, "Concentración")
        moment = _optional_choice("momento", MOMENT_CHOICES, "Momento")
        climate = _optional_choice("clima", CLIMATE_CHOICES, "Clima")
        occasion = _optional_choice("ocasion", OCCASION_CHOICES, "Ocasión")

        def _int(key, label, default=None, min_value=None, max_value=None):
            value = raw[key]
            if value in (None, ""):
                return default
            try:
                n = int(value)
            except (TypeError, ValueError):
                errors.append(f"{label} debe ser un número entero.")
                return default
            if min_value is not None and n < min_value:
                errors.append(f"{label} no puede ser menor a {min_value}.")
            if max_value is not None and n > max_value:
                errors.append(f"{label} no puede ser mayor a {max_value}.")
            return n

        volume_ml = _int("ml_referencia", "ML de referencia")
        release_year = _int("anio", "Año")
        projection = _int("proyeccion", "Proyección", default=60, min_value=0, max_value=100)
        if projection is None:
            projection = 60

        rating = "0"
        rating_raw = raw["calificacion"]
        if rating_raw not in (None, ""):
            try:
                rating = str(float(str(rating_raw).replace(",", ".")))
            except ValueError:
                errors.append("La calificación debe ser un número.")

        def _notes(key, label):
            tokens = [t.strip() for t in _text(raw[key]).split(",") if t.strip()]
            ids = []
            for token in tokens:
                note = Note.objects.filter(name__iexact=token).first()
                if not note:
                    errors.append(f"{label}: la nota '{token}' no existe.")
                else:
                    ids.append(note.pk)
            return ids

        notes_top_ids = _notes("notas_salida", "Notas de salida")
        notes_heart_ids = _notes("notas_corazon", "Notas de corazón")
        notes_base_ids = _notes("notas_fondo", "Notas de fondo")

        accord_family_ids = []
        for key in ("acorde_1", "acorde_2", "acorde_3", "acorde_4"):
            token = _text(raw[key])
            if not token:
                continue
            family = ScentFamily.objects.filter(name__iexact=token).first()
            if not family:
                errors.append(f"Acorde: la familia olfativa '{token}' no existe.")
            else:
                accord_family_ids.append(family.pk)

        sale_price = None
        if raw["precio_venta"] in (None, ""):
            errors.append("El precio de venta es obligatorio.")
        else:
            try:
                sale_price = int(raw["precio_venta"])
            except (TypeError, ValueError):
                errors.append("El precio de venta debe ser un número.")

        purchase_price = 0
        if raw["precio_compra"] not in (None, ""):
            try:
                purchase_price = int(raw["precio_compra"])
            except (TypeError, ValueError):
                errors.append("El precio de compra debe ser un número.")

        stock = []
        for column in self.import_template_extra_columns():
            warehouse_id = int(column.key.split("_", 1)[1])
            qty_raw = raw.get(column.key)
            if qty_raw in (None, ""):
                continue
            try:
                qty = int(qty_raw)
            except (TypeError, ValueError):
                errors.append(f"{column.label}: la cantidad debe ser un número entero.")
                continue
            if qty < 0:
                errors.append(f"{column.label}: la cantidad no puede ser negativa.")
                continue
            stock.append({"warehouse_id": warehouse_id, "quantity": qty})

        def _url(key, label):
            text = _text(raw[key])
            if not text:
                return ""
            if not text.lower().startswith(("http://", "https://")):
                errors.append(f"{label}: el enlace debe empezar por http:// o https://.")
                return ""
            return text

        photo_main = _url("foto_principal", "Foto principal")
        photo_alt1 = _url("foto_angulo_2", "Foto — ángulo 2")
        photo_alt2 = _url("foto_angulo_3", "Foto — ángulo 3")

        # "create" solo para la primera fila que trae una fragancia nueva
        # (ni en la base de datos ni ya vista antes en este mismo archivo);
        # cualquier fila siguiente con la misma marca+nombre es "update" —
        # le agrega esta presentación (tamaño) a la fragancia existente,
        # no crea una fragancia aparte.
        seen = context.setdefault("seen_products", set())
        product_key = (brand_name.lower(), name.lower())
        already_in_db = bool(brand_name and name and Product.objects.filter(brand__name__iexact=brand_name, name__iexact=name).exists())
        action = "update" if (already_in_db or product_key in seen) else "create"
        if brand_name and name:
            seen.add(product_key)

        cleaned = {
            "brand_name": brand_name,
            "name": name,
            "gender": gender or "",
            "country": _text(raw["pais"]),
            "concentration": concentration,
            "volume_ml": volume_ml,
            "longevity": _text(raw["duracion"]),
            "release_year": release_year,
            "profile": _text(raw["perfil"]),
            "description": _text(raw["descripcion"]),
            "projection": projection,
            "moment": moment,
            "climate": climate,
            "occasion": occasion,
            "is_bestseller": parse_bool(raw["mas_vendido"]),
            "is_new": parse_bool(raw["nuevo"]),
            "rating": rating,
            "notes_top_ids": notes_top_ids,
            "notes_heart_ids": notes_heart_ids,
            "notes_base_ids": notes_base_ids,
            "accord_family_ids": accord_family_ids,
            "size": size,
            "sale_price": sale_price,
            "purchase_price": purchase_price,
            "stock": stock,
            "photo_main": photo_main,
            "photo_alt1": photo_alt1,
            "photo_alt2": photo_alt2,
        }

        return RowResult(
            row_number=row_number,
            natural_key=natural_key,
            action=action,
            cleaned=cleaned if not errors else None,
            errors=errors,
        )

    def import_commit_row(self, request, cleaned):
        brand = Brand.objects.filter(name__iexact=cleaned["brand_name"]).first()
        if not brand:
            brand = Brand.objects.create(name=cleaned["brand_name"])

        product = Product.objects.filter(brand=brand, name__iexact=cleaned["name"]).first()
        created = product is None
        product = product or Product(brand=brand)
        product.brand = brand
        product.name = cleaned["name"]
        product.gender = cleaned["gender"]
        product.country = cleaned["country"]
        product.concentration = cleaned["concentration"]
        product.volume_ml = cleaned["volume_ml"]
        product.longevity = cleaned["longevity"]
        product.release_year = cleaned["release_year"]
        product.profile = cleaned["profile"]
        product.description = cleaned["description"]
        product.projection = cleaned["projection"]
        product.moment = cleaned["moment"]
        product.climate = cleaned["climate"]
        product.occasion = cleaned["occasion"]
        product.is_bestseller = cleaned["is_bestseller"]
        product.is_new = cleaned["is_new"]
        product.rating = cleaned["rating"]
        product.save()

        # Acordes/notas se reemplazan por lo que diga esta fila (en un
        # archivo bien llenado todas las filas de la misma fragancia traen
        # los mismos acordes/notas, así que da igual cuál "gane").
        product.accords.all().delete()
        ProductAccord.objects.bulk_create([
            ProductAccord(product=product, family_id=family_id, order=i)
            for i, family_id in enumerate(cleaned["accord_family_ids"])
        ])

        product.notes_top.set(cleaned["notes_top_ids"])
        product.notes_heart.set(cleaned["notes_heart_ids"])
        product.notes_base.set(cleaned["notes_base_ids"])

        # El tamaño/precio de ESTA fila se agrega o actualiza sin tocar las
        # demás presentaciones que ya tenga la fragancia — así varias filas
        # con la misma marca+nombre y distinto ml se van sumando a la misma
        # ficha en vez de reemplazarse entre sí.
        ProductSize.objects.update_or_create(
            product=product, size=cleaned["size"],
            defaults={"sale_price": cleaned["sale_price"], "purchase_price": cleaned["purchase_price"]},
        )

        # Igual con el stock: solo se toca la bodega/tamaño de esta fila —
        # una bodega que no fue columna en este archivo (ej. se desactivó
        # después de descargar la plantilla) queda intacta.
        for entry in cleaned["stock"]:
            Stock.objects.update_or_create(
                product=product, warehouse_id=entry["warehouse_id"], size=cleaned["size"],
                defaults={"quantity": entry["quantity"]},
            )

        warnings = []
        for field_name, url, label in (
            ("main_image", cleaned["photo_main"], "foto principal"),
            ("alt_image_1", cleaned["photo_alt1"], "foto — ángulo 2"),
            ("alt_image_2", cleaned["photo_alt2"], "foto — ángulo 3"),
        ):
            if not url:
                continue
            content = download_image(url)
            if content:
                getattr(product, field_name).save(content.name, content, save=True)
            else:
                warnings.append(f"no se pudo descargar la {label}")
        if warnings:
            product._import_warnings = warnings

        return product, created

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
