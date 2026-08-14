from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from catalog.models import Brand, Note, Product, ProductAccord, ProductSize, Review, ScentFamily

SCENT_FAMILIES = [
    {"icon_key": "citrus", "name": "Cítrico", "blurb": "La chispa inicial. Abre la fragancia y despierta la piel en los primeros minutos.", "order": 0, "color": "#539B3A", "intensity": 2},
    {"icon_key": "floral", "name": "Floral", "blurb": "El corazón clásico de la perfumería. Delicado, envolvente y nunca predecible.", "order": 1, "color": "#9B3A4A", "intensity": 3},
    {"icon_key": "spice", "name": "Especiado", "blurb": "Calidez y carácter. Azafrán, canela y pimienta que dejan huella al pasar.", "order": 2, "color": "#9B733A", "intensity": 4},
    {"icon_key": "woody", "name": "Amaderado", "blurb": "Estructura y elegancia. La madera sostiene el perfume durante horas sobre la piel.", "order": 3, "color": "#6B9B3A", "intensity": 4},
    {"icon_key": "amber", "name": "Ámbar", "blurb": "Lujo oriental en su forma más densa. Resinas dulces, balsámicas y envolventes.", "order": 4, "color": "#939B3A", "intensity": 5},
    {"icon_key": "musk", "name": "Almizclado", "blurb": "Piel limpia y aura cercana. El acorde que hace que el perfume se sienta tuyo.", "order": 5, "color": "#423A9B", "intensity": 3},
    {"icon_key": "sweet", "name": "Dulce", "blurb": "Gourmand sin exceso. Vainilla y caramelo para quien quiere ser recordado.", "order": 6, "color": "#9B3A7B", "intensity": 4},
    {"icon_key": "fresh", "name": "Fresco", "blurb": "Aire, agua y menta. Ligereza absoluta para el clima cálido de la ciudad.", "order": 7, "color": "#3A9B8B", "intensity": 2},
]

# Nota -> ícono de familia olfativa (por nombre de la familia por defecto, no
# por icon_key, para que quede claro cuál asignar aunque luego se renombren).
NOTE_CATEGORY = {
    "Pera": "citrus", "Mandarina": "citrus", "Bergamota": "citrus", "Manzana": "citrus",
    "Piña": "citrus", "Limón": "citrus", "Grosella": "citrus", "Durazno": "citrus", "Champagne": "citrus",
    "Rosa": "floral", "Jazmín": "floral", "Jazmín sambac": "floral", "Orquídea": "floral",
    "Geranio": "floral", "Osmanto": "floral", "Rosa de Taif": "floral", "Iris": "floral",
    "Gardenia": "floral", "Muguet": "floral", "Flor de loto": "floral", "Tuberosa": "floral",
    "Canela": "spice", "Nuez moscada": "spice", "Azafrán": "spice", "Cardamomo": "spice",
    "Anís": "spice", "Aldehídos": "spice",
    "Cedro": "woody", "Sándalo": "woody", "Madera de cachemira": "woody", "Abedul": "woody",
    "Ámbar": "amber", "Oud": "amber", "Incienso": "amber",
    "Almizcle": "musk", "Almizcle blanco": "musk", "Cuero": "musk", "Pachulí": "musk",
    "Vainilla": "sweet", "Haba tonka": "sweet", "Cacao": "sweet", "Avellana": "sweet",
    "Dátil": "sweet", "Almendra": "sweet", "Café": "sweet", "Ron dorado": "sweet",
    "Romero": "fresh", "Lavanda": "fresh", "Té": "fresh", "Notas acuáticas": "fresh",
}

BRANDS = ["Lattafa", "Armaf", "Emper", "Zakat", "Azzaro", "Carolina Herrera"]

# price_100 = precio de referencia del tamaño de 100ml; sizes_ml = tamaños que
# vende esa fragancia. A partir de ahí se genera un precio propio por cada ML
# (más no es solo un múltiplo: en catalog.Product cada tamaño guarda su
# propio precio, editable de forma independiente desde el admin).
PRODUCTS = [
    {"brand": "Lattafa", "name": "Khamrah", "gender": "unisex", "sizes_ml": [50, 100], "price_100": 215000, "bestseller": True, "new": False, "stock": 18, "rating": 4.8, "reviews": 132,
     "notes": {"top": ["Canela", "Nuez moscada"], "heart": ["Dátil", "Rosa"], "base": ["Ámbar", "Vainilla", "Oud"]},
     "desc": "Especias cálidas y dátil sobre un fondo de oud y vainilla: una fragancia envolvente pensada para dejar huella.",
     "projection": 94, "moment": "noche", "climate": "frio", "occasion": "evento", "accord": ["sweet", "spice", "amber"], "country": "Emiratos Árabes Unidos", "concentration": "edp", "longevity": "9-10 horas", "release_year": 2022},
    {"brand": "Lattafa", "name": "Yara", "gender": "femenino", "sizes_ml": [50, 100], "price_100": 180000, "bestseller": True, "new": False, "stock": 14, "rating": 4.7, "reviews": 98,
     "notes": {"top": ["Pera", "Mandarina"], "heart": ["Jazmín", "Orquídea"], "base": ["Haba tonka", "Cedro", "Almizcle"]},
     "desc": "Un floral afrutado luminoso, con jazmín y almizcle de fondo. Ideal para el día a día con carácter.",
     "projection": 90, "moment": "noche", "climate": "frio", "occasion": "diario", "accord": ["floral", "sweet", "musk"], "country": "Emiratos Árabes Unidos", "concentration": "edp", "longevity": "8-9 horas", "release_year": 2020},
    {"brand": "Lattafa", "name": "Ana Abiyedh", "gender": "masculino", "sizes_ml": [50, 100], "price_100": 165000, "bestseller": False, "new": False, "stock": 9, "rating": 4.5, "reviews": 41,
     "notes": {"top": ["Bergamota", "Manzana"], "heart": ["Lavanda", "Geranio"], "base": ["Almizcle blanco", "Sándalo"]},
     "desc": "Fresco y limpio, con lavanda y almizcle blanco. Una fragancia versátil para cualquier ocasión.",
     "projection": 55, "moment": "dia", "climate": "calido", "occasion": "diario", "accord": ["fresh", "floral", "musk"], "country": "Emiratos Árabes Unidos", "concentration": "edt", "longevity": "6-8 horas", "release_year": 2019},
    {"brand": "Lattafa", "name": "Fakhar", "gender": "masculino", "sizes_ml": [50, 100], "price_100": 180000, "bestseller": False, "new": True, "stock": 11, "rating": 4.6, "reviews": 27,
     "notes": {"top": ["Piña", "Azafrán"], "heart": ["Rosa", "Canela"], "base": ["Oud", "Ámbar"]},
     "desc": "Piña y azafrán en salida, oud y ámbar en el fondo: lujo oriental en cada aplicación.",
     "projection": 84, "moment": "noche", "climate": "frio", "occasion": "evento", "accord": ["amber", "spice", "citrus"], "country": "Emiratos Árabes Unidos", "concentration": "edp", "longevity": "7-8 horas", "release_year": 2021},
    {"brand": "Lattafa", "name": "Oud Mood", "gender": "unisex", "sizes_ml": [50, 100], "price_100": 225000, "bestseller": False, "new": True, "stock": 3, "rating": 4.7, "reviews": 19,
     "notes": {"top": ["Azafrán", "Oud"], "heart": ["Rosa", "Incienso"], "base": ["Ámbar", "Sándalo", "Almizcle"]},
     "desc": "Oud puro con azafrán e incienso. Una composición intensa para quienes buscan algo distinto.",
     "projection": 88, "moment": "noche", "climate": "frio", "occasion": "evento", "accord": ["amber", "woody", "musk"], "country": "Emiratos Árabes Unidos", "concentration": "edp", "longevity": "8-10 horas", "release_year": 2021},
    {"brand": "Armaf", "name": "Club de Nuit Intense Man", "gender": "masculino", "sizes_ml": [50, 100], "price_100": 195000, "bestseller": True, "new": False, "stock": 22, "rating": 4.9, "reviews": 156,
     "notes": {"top": ["Piña", "Limón", "Manzana"], "heart": ["Abedul", "Jazmín"], "base": ["Almizcle", "Vainilla", "Avellana"]},
     "desc": "El clásico de culto de Armaf: piña, abedul y vainilla en una estela que dura todo el día.",
     "projection": 92, "moment": "noche", "climate": "frio", "occasion": "evento", "accord": ["woody", "amber", "citrus"], "country": "Emiratos Árabes Unidos", "concentration": "edt", "longevity": "8-9 horas", "release_year": 2015},
    {"brand": "Armaf", "name": "Club de Nuit Woman", "gender": "femenino", "sizes_ml": [50, 100], "price_100": 195000, "bestseller": False, "new": False, "stock": 0, "rating": 4.6, "reviews": 64,
     "notes": {"top": ["Mandarina", "Grosella"], "heart": ["Rosa", "Jazmín"], "base": ["Pachulí", "Vainilla", "Ámbar"]},
     "desc": "Frutal y floral, con fondo de pachulí y vainilla. La versión femenina del ícono de Armaf.",
     "projection": 74, "moment": "dia", "climate": "calido", "occasion": "cita", "accord": ["floral", "citrus", "musk"], "country": "Emiratos Árabes Unidos", "concentration": "edp", "longevity": "6-7 horas", "release_year": 2015},
    {"brand": "Armaf", "name": "Tres Nuit", "gender": "femenino", "sizes_ml": [50, 100], "price_100": 175000, "bestseller": False, "new": False, "stock": 13, "rating": 4.4, "reviews": 36,
     "notes": {"top": ["Pera", "Mandarina"], "heart": ["Jazmín", "Muguet"], "base": ["Almizcle", "Vainilla", "Madera de cachemira"]},
     "desc": "Delicada y floral, con jazmín y muguet. Fresca, elegante y fácil de llevar.",
     "projection": 60, "moment": "dia", "climate": "calido", "occasion": "diario", "accord": ["floral", "sweet", "musk"], "country": "Emiratos Árabes Unidos", "concentration": "edp", "longevity": "6-7 horas", "release_year": 2016},
    {"brand": "Emper", "name": "Al Fares", "gender": "masculino", "sizes_ml": [50, 100], "price_100": 150000, "bestseller": False, "new": True, "stock": 16, "rating": 4.3, "reviews": 22,
     "notes": {"top": ["Bergamota", "Cardamomo"], "heart": ["Cuero", "Geranio"], "base": ["Sándalo", "Ámbar"]},
     "desc": "Cardamomo y cuero con fondo amaderado. Una fragancia masculina de carácter discreto.",
     "projection": 65, "moment": "noche", "climate": "frio", "occasion": "cita", "accord": ["spice", "woody", "amber"], "country": "Emiratos Árabes Unidos", "concentration": "edp", "longevity": "6-8 horas", "release_year": 2018},
    {"brand": "Emper", "name": "Osmanthus", "gender": "femenino", "sizes_ml": [50, 100], "price_100": 150000, "bestseller": False, "new": False, "stock": 8, "rating": 4.4, "reviews": 18,
     "notes": {"top": ["Durazno", "Osmanto"], "heart": ["Té", "Flor de loto"], "base": ["Almizcle", "Madera de cachemira"]},
     "desc": "Durazno y flor de osmanto sobre té y madera de cachemira. Suave y sofisticada.",
     "projection": 56, "moment": "dia", "climate": "calido", "occasion": "diario", "accord": ["floral", "sweet", "woody"], "country": "Emiratos Árabes Unidos", "concentration": "edp", "longevity": "5-6 horas", "release_year": 2019},
    {"brand": "Zakat", "name": "Oud Royal", "gender": "unisex", "sizes_ml": [50, 100], "price_100": 230000, "bestseller": True, "new": False, "stock": 10, "rating": 4.8, "reviews": 77,
     "notes": {"top": ["Azafrán", "Cardamomo"], "heart": ["Rosa de Taif", "Oud"], "base": ["Ámbar", "Almizcle", "Sándalo"]},
     "desc": "Azafrán, rosa de Taif y oud: la expresión más lujosa de la casa Zakat.",
     "projection": 86, "moment": "noche", "climate": "frio", "occasion": "evento", "accord": ["amber", "woody", "spice"], "country": "Emiratos Árabes Unidos", "concentration": "edp", "longevity": "8-9 horas", "release_year": 2023},
    {"brand": "Zakat", "name": "Amber Musk", "gender": "unisex", "sizes_ml": [50, 100], "price_100": 190000, "bestseller": False, "new": True, "stock": 12, "rating": 4.5, "reviews": 14,
     "notes": {"top": ["Bergamota", "Incienso"], "heart": ["Ámbar", "Iris"], "base": ["Almizcle blanco", "Haba tonka"]},
     "desc": "Ámbar e iris sobre almizcle blanco. Cálida, envolvente y de larga duración.",
     "projection": 70, "moment": "noche", "climate": "frio", "occasion": "evento", "accord": ["amber", "floral", "musk"], "country": "Emiratos Árabes Unidos", "concentration": "edp", "longevity": "7-9 horas", "release_year": 2022},
    {"brand": "Azzaro", "name": "Chrome", "gender": "masculino", "sizes_ml": [30, 50, 100], "price_100": 320000, "bestseller": False, "new": False, "stock": 15, "rating": 4.6, "reviews": 88,
     "notes": {"top": ["Bergamota", "Limón", "Romero"], "heart": ["Notas acuáticas", "Geranio"], "base": ["Cedro", "Almizcle", "Sándalo"]},
     "desc": "Cítricos y notas acuáticas sobre cedro y almizcle. Fresco, deportivo, atemporal.",
     "projection": 52, "moment": "dia", "climate": "calido", "occasion": "diario", "accord": ["fresh", "citrus", "musk"], "country": "Francia", "concentration": "edt", "longevity": "4-5 horas", "release_year": 1996},
    {"brand": "Azzaro", "name": "The Most Wanted", "gender": "masculino", "sizes_ml": [30, 50, 100], "price_100": 350000, "bestseller": True, "new": False, "stock": 9, "rating": 4.9, "reviews": 141,
     "notes": {"top": ["Cardamomo", "Ron dorado"], "heart": ["Haba tonka", "Lavanda"], "base": ["Cacao", "Ámbar", "Cuero"]},
     "desc": "Ron dorado y cacao sobre cuero y ámbar. Una fragancia audaz para ocasiones especiales.",
     "projection": 80, "moment": "noche", "climate": "frio", "occasion": "evento", "accord": ["spice", "amber", "woody"], "country": "Francia", "concentration": "edp", "longevity": "7-8 horas", "release_year": 2021},
    {"brand": "Azzaro", "name": "Wanted", "gender": "masculino", "sizes_ml": [30, 50, 100], "price_100": 300000, "bestseller": False, "new": True, "stock": 2, "rating": 4.5, "reviews": 53,
     "notes": {"top": ["Manzana", "Limón", "Anís"], "heart": ["Lavanda", "Canela"], "base": ["Cuero", "Ámbar", "Pachulí"]},
     "desc": "Manzana y anís con fondo de cuero y pachulí. Carácter y frescura en equilibrio.",
     "projection": 58, "moment": "dia", "climate": "calido", "occasion": "cita", "accord": ["spice", "citrus", "woody"], "country": "Francia", "concentration": "edt", "longevity": "5-6 horas", "release_year": 2016},
    {"brand": "Carolina Herrera", "name": "CH Men", "gender": "masculino", "sizes_ml": [30, 50, 100], "price_100": 340000, "bestseller": False, "new": False, "stock": 7, "rating": 4.6, "reviews": 69,
     "notes": {"top": ["Aldehídos", "Mandarina"], "heart": ["Jazmín", "Cedro"], "base": ["Cuero", "Sándalo", "Almizcle"]},
     "desc": "Aldehídos y cedro sobre cuero y almizcle. Elegancia clásica con firma inconfundible.",
     "projection": 68, "moment": "noche", "climate": "frio", "occasion": "cita", "accord": ["woody", "spice", "musk"], "country": "España", "concentration": "edt", "longevity": "6-8 horas", "release_year": 1999},
    {"brand": "Carolina Herrera", "name": "Good Girl", "gender": "femenino", "sizes_ml": [30, 50, 100], "price_100": 420000, "bestseller": True, "new": False, "stock": 6, "rating": 4.9, "reviews": 210,
     "notes": {"top": ["Almendra", "Café"], "heart": ["Jazmín sambac", "Tuberosa"], "base": ["Haba tonka", "Cacao", "Ámbar"]},
     "desc": "Almendra y café sobre haba tonka y cacao. Sensual, dulce y absolutamente icónica.",
     "projection": 82, "moment": "noche", "climate": "frio", "occasion": "evento", "accord": ["sweet", "floral", "woody"], "country": "España", "concentration": "edp", "longevity": "7-8 horas", "release_year": 2016},
    {"brand": "Carolina Herrera", "name": "212 VIP", "gender": "femenino", "sizes_ml": [30, 50, 100], "price_100": 380000, "bestseller": False, "new": True, "stock": 5, "rating": 4.7, "reviews": 58,
     "notes": {"top": ["Champagne", "Azafrán"], "heart": ["Gardenia", "Jazmín"], "base": ["Almizcle", "Ámbar", "Vainilla"]},
     "desc": "Champagne y azafrán sobre gardenia y ámbar. Glamour puro para la noche.",
     "projection": 62, "moment": "noche", "climate": "calido", "occasion": "evento", "accord": ["sweet", "amber", "floral"], "country": "España", "concentration": "edp", "longevity": "5-6 horas", "release_year": 2015},
]

REVIEW_POOL = [
    {"name": "María J.", "rating": 5, "comment": "Huele exactamente igual al original, llegó súper rápido."},
    {"name": "Carlos R.", "rating": 5, "comment": "Excelente atención por WhatsApp, resolvieron todas mis dudas."},
    {"name": "Daniela G.", "rating": 4, "comment": "Buena duración, el empaque llegó impecable."},
    {"name": "Andrés M.", "rating": 5, "comment": "Ya es mi tercera compra, siempre 100% originales."},
    {"name": "Valentina P.", "rating": 4, "comment": "Me encantó la fragancia, un poco más cara que en otros lugares pero vale la pena."},
    {"name": "Santiago L.", "rating": 5, "comment": "Llegó antes de lo esperado, tal cual se veía en fotos."},
]
DAYS_AGO_POOL = [3, 7, 14, 30, 60, 90]


def _round5000(n):
    return round(n / 5000) * 5000


def _price_dict(sizes_ml, price_100):
    """Genera un precio inicial por cada tamaño a partir del precio de
    referencia de 100ml, solo para poblar el seed — luego cada tamaño se
    edita de forma independiente desde el admin."""
    prices = {}
    for ml in sizes_ml:
        if ml == 100:
            prices[str(ml)] = price_100
        elif ml == 50:
            prices[str(ml)] = int(_round5000(price_100 * 0.65))
        else:
            prices[str(ml)] = int(_round5000(price_100 * 0.45))
    return prices


class Command(BaseCommand):
    help = "Carga familias olfativas, marcas, notas, fragancias y reseñas de ejemplo para Lux Oud."

    def add_arguments(self, parser):
        parser.add_argument("--flush", action="store_true", help="Elimina el catálogo existente antes de sembrar.")

    @transaction.atomic
    def handle(self, *args, **options):
        if options["flush"]:
            Review.objects.all().delete()
            Product.objects.all().delete()
            Brand.objects.all().delete()
            Note.objects.all().delete()
            ScentFamily.objects.all().delete()
            self.stdout.write("Catálogo anterior eliminado.")

        family_objs = {}
        for f in SCENT_FAMILIES:
            family, _ = ScentFamily.objects.update_or_create(
                icon_key=f["icon_key"],
                defaults={"name": f["name"], "blurb": f["blurb"], "order": f["order"], "color": f["color"], "intensity": f["intensity"]},
            )
            family_objs[f["icon_key"]] = family

        brand_objs = {}
        for i, name in enumerate(BRANDS):
            brand, _ = Brand.objects.get_or_create(name=name, defaults={"order": i})
            brand_objs[name] = brand

        note_objs = {}
        for label, icon_key in NOTE_CATEGORY.items():
            note, _ = Note.objects.get_or_create(name=label, defaults={"category": family_objs[icon_key]})
            note_objs[label] = note

        now = timezone.now()
        created_products = 0
        created_reviews = 0

        for p in PRODUCTS:
            product, created = Product.objects.update_or_create(
                brand=brand_objs[p["brand"]],
                name=p["name"],
                defaults={
                    "gender": p["gender"],
                    "stock": p["stock"],
                    "is_bestseller": p["bestseller"],
                    "is_new": p["new"],
                    "rating": p["rating"],
                    "description": p["desc"],
                    "projection": p["projection"],
                    "moment": p["moment"],
                    "climate": p["climate"],
                    "occasion": p["occasion"],
                    "country": p["country"],
                    "concentration": p["concentration"],
                    "longevity": p["longevity"],
                    "release_year": p["release_year"],
                },
            )
            for ml, sale_price in _price_dict(p["sizes_ml"], p["price_100"]).items():
                ProductSize.objects.update_or_create(
                    product=product, size=int(ml), defaults={"sale_price": sale_price},
                )
            product.notes_top.set([note_objs[n] for n in p["notes"]["top"]])
            product.notes_heart.set([note_objs[n] for n in p["notes"]["heart"]])
            product.notes_base.set([note_objs[n] for n in p["notes"]["base"]])
            for order, icon_key in enumerate(p["accord"]):
                ProductAccord.objects.update_or_create(
                    product=product, order=order, defaults={"family": family_objs[icon_key]},
                )
            created_products += 1

            if not product.reviews.exists():
                idx = PRODUCTS.index(p)
                i1 = idx % len(REVIEW_POOL)
                i2 = (idx + 3) % len(REVIEW_POOL)
                for i in (i1, i2):
                    r = REVIEW_POOL[i]
                    review = Review.objects.create(product=product, name=r["name"], rating=r["rating"], comment=r["comment"])
                    days_ago = DAYS_AGO_POOL[(idx + REVIEW_POOL.index(r)) % len(DAYS_AGO_POOL)]
                    Review.objects.filter(pk=review.pk).update(created_at=now - timedelta(days=days_ago))
                    created_reviews += 1

        self.stdout.write(self.style.SUCCESS(
            f"Listo: {len(family_objs)} familias, {len(brand_objs)} marcas, {len(note_objs)} notas, {created_products} fragancias, {created_reviews} reseñas."
        ))
