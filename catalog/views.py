from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, render

from .constants import GENDER_BANNERS
from .models import AVAILABLE_SIZE_CHOICES, Brand, CONCENTRATION_CHOICES, GENDER_CHOICES, Product, ScentFamily

DEFAULT_MAX_PRICE = 450000


def _equal_pct(n):
    """Reparto igual entre n familias que sume exactamente 100 (mayor resto)."""
    if n <= 0:
        return []
    base, remainder = divmod(100, n)
    return [base + (1 if i < remainder else 0) for i in range(n)]


def _family_cards(selected_key=None):
    families = list(ScentFamily.objects.prefetch_related("notes").order_by("order"))
    cards = []
    for i, family in enumerate(families):
        linked = Product.objects.filter(accords__family=family).distinct()
        moods = set()
        for p in linked:
            if p.moment:
                moods.add(p.get_moment_display().upper())
            if p.climate:
                moods.add(p.get_climate_display().upper())
            if p.occasion:
                moods.add(p.get_occasion_display().upper())
        cards.append({
            "family": family,
            "index": i,
            "is_selected": family.icon_key == selected_key,
            "count": linked.count(),
            "notes": list(family.notes.values_list("name", flat=True)[:4]),
            "moods": list(moods)[:3],
        })
    return cards


def home(request):
    products = Product.objects.select_related("brand").prefetch_related("size_prices", "accords__family")
    selected_family = request.GET.get("familia")
    if not selected_family:
        first_family = ScentFamily.objects.order_by("order").first()
        selected_family = first_family.icon_key if first_family else None
    families = _family_cards(selected_family)
    families_json = [
        {
            "key": c["family"].icon_key,
            "name": c["family"].name,
            "color": c["family"].color,
            "intensity": c["family"].intensity,
            "desc": c["family"].blurb,
            "notes": c["notes"],
            "moods": c["moods"],
            "count": c["count"],
        }
        for c in families
    ]

    gender_tiles = []
    for banner in GENDER_BANNERS:
        gender_tiles.append({
            **banner,
            "count": products.filter(gender=banner["gender"]).count(),
        })

    context = {
        "products": products,
        "bestsellers": products.filter(is_bestseller=True)[:8],
        "new_arrivals": products.filter(is_new=True)[:8],
        "all_selection": products.order_by("-is_bestseller", "-is_new")[:8],
        "total_products": products.count(),
        "families": families,
        "families_json": families_json,
        "selected_family_key": selected_family,
        "brands": Brand.objects.all(),
        "gender_tiles": gender_tiles,
        "is_home": True,
        "active_nav": "home",
    }
    return render(request, "catalog/home.html", context)


def catalog_view(request):
    qs = Product.objects.select_related("brand").prefetch_related("size_prices", "accords__family")

    selected_brands = request.GET.getlist("brand")
    selected_genders = request.GET.getlist("gender")
    selected_sizes = [int(s) for s in request.GET.getlist("size") if s.isdigit()]
    selected_concentrations = request.GET.getlist("concentration")
    max_price = int(request.GET.get("max_price") or DEFAULT_MAX_PRICE)
    in_stock_only = request.GET.get("in_stock") == "1"
    query = request.GET.get("q", "").strip()
    sort = request.GET.get("sort", "relevance")

    if selected_brands:
        qs = qs.filter(brand__slug__in=selected_brands)
    if selected_genders:
        qs = qs.filter(gender__in=selected_genders)
    if selected_concentrations:
        qs = qs.filter(concentration__in=selected_concentrations)
    if in_stock_only:
        qs = qs.exclude(stock=0)
    if query:
        qs = qs.filter(Q(name__icontains=query) | Q(brand__name__icontains=query))

    products = [p for p in qs if p.price_from <= max_price]
    if selected_sizes:
        products = [p for p in products if any(s in p.available_sizes for s in selected_sizes)]

    if sort == "price-asc":
        products.sort(key=lambda p: p.price_from)
    elif sort == "price-desc":
        products.sort(key=lambda p: -p.price_from)
    elif sort == "newest":
        products.sort(key=lambda p: not p.is_new)
    elif sort == "duration":
        products.sort(key=lambda p: -p.projection)
    else:
        products.sort(key=lambda p: not p.is_bestseller)

    active_filter_count = (
        len(selected_brands) + len(selected_genders) + len(selected_sizes) + len(selected_concentrations)
        + (1 if in_stock_only else 0) + (1 if max_price < DEFAULT_MAX_PRICE else 0)
    )

    brand_filters = [
        {"value": b.slug, "label": b.name, "count": b.products.count(), "checked": b.slug in selected_brands}
        for b in Brand.objects.annotate(n=Count("products")).order_by("-n")
    ]
    gender_filters = [
        {"value": key, "label": label, "count": Product.objects.filter(gender=key).count(), "checked": key in selected_genders}
        for key, label in GENDER_CHOICES
    ]
    size_filters = [
        {"value": s, "label": f"{s} ml", "count": Product.objects.filter(size_prices__size=s).distinct().count(), "checked": s in selected_sizes}
        for s in AVAILABLE_SIZE_CHOICES
    ]
    concentration_filters = [
        {"value": key, "label": label, "count": Product.objects.filter(concentration=key).count(), "checked": key in selected_concentrations}
        for key, label in CONCENTRATION_CHOICES
    ]

    context = {
        "products": products,
        "brand_filters": brand_filters,
        "gender_filters": gender_filters,
        "size_filters": size_filters,
        "concentration_filters": concentration_filters,
        "selected_brands": selected_brands,
        "selected_genders": selected_genders,
        "selected_sizes": selected_sizes,
        "selected_concentrations": selected_concentrations,
        "max_price": max_price,
        "default_max_price": DEFAULT_MAX_PRICE,
        "in_stock_only": in_stock_only,
        "query": query,
        "sort": sort,
        "active_filter_count": active_filter_count,
        "active_nav": "catalog",
    }
    return render(request, "catalog/catalog.html", context)


def product_detail(request, slug):
    product = get_object_or_404(
        Product.objects.select_related("brand").prefetch_related("size_prices", "accords__family"), slug=slug,
    )
    related = (
        Product.objects.select_related("brand")
        .prefetch_related("size_prices")
        .filter(Q(brand=product.brand) | Q(gender=product.gender))
        .exclude(pk=product.pk)
        .distinct()[:6]
    )
    selected_size = int(request.GET.get("size") or product.min_size)
    if selected_size not in product.available_sizes:
        selected_size = product.available_sizes[-1] if product.available_sizes else 0

    accord = product.accord
    accord_rows = [{"family": f, "pct": p} for f, p in zip(accord, _equal_pct(len(accord)))]
    specs = [
        {"k": "País de origen", "v": product.country or "—"},
        {"k": "Año", "v": product.release_year or "—"},
        {"k": "Duración en piel", "v": product.longevity or "—"},
        {"k": "Concentración", "v": product.get_concentration_display() if product.concentration else "—"},
        {"k": "Género", "v": product.get_gender_display()},
    ]

    pyramid = [
        {"key": "salida", "label": "Salida", "time": "0 – 30 min", "notes": list(product.notes_top.values_list("name", flat=True))},
        {"key": "corazon", "label": "Corazón", "time": "30 min – 3 h", "notes": list(product.notes_heart.values_list("name", flat=True))},
        {"key": "fondo", "label": "Fondo", "time": f"3 h – {product.longevity}" if product.longevity else "3 h+", "notes": list(product.notes_base.values_list("name", flat=True))},
    ]

    usage_rows = [
        {"key": "MOMENTO", "options": [(k, v) for k, v in product._meta.get_field("moment").choices], "selected": product.moment},
        {"key": "CLIMA", "options": [(k, v) for k, v in product._meta.get_field("climate").choices], "selected": product.climate},
        {"key": "OCASIÓN", "options": [(k, v) for k, v in product._meta.get_field("occasion").choices], "selected": product.occasion},
    ]

    context = {
        "product": product,
        "related_products": related,
        "reviews": product.reviews.all()[:6],
        "selected_size": selected_size,
        "selected_price": product.get_price(selected_size),
        "notes_top": product.notes_top.all(),
        "notes_heart": product.notes_heart.all(),
        "notes_base": product.notes_base.all(),
        "accord": accord,
        "accord_rows": accord_rows,
        "specs": specs,
        "pyramid": pyramid,
        "usage_rows": usage_rows,
        "active_nav": "catalog",
    }
    return render(request, "catalog/product_detail.html", context)
