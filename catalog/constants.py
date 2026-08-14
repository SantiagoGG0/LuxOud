import math

WHEEL_RADIUS = 195


def scent_wheel_nodes():
    # x/y are pre-formatted as plain strings (not float) so Django's locale-aware
    # number formatting (es -> comma decimal separator) can't corrupt the
    # inline `calc(50% + {{ f.x }}px)` CSS used to place each node on the wheel.
    from .models import ScentFamily

    families = list(ScentFamily.objects.all())
    nodes = []
    n = len(families)
    for i, family in enumerate(families):
        angle = math.radians(i * (360 / n) - 90) if n else 0
        nodes.append({
            "category": family.icon_key,
            "label": family.name,
            "blurb": family.blurb,
            "x": f"{math.cos(angle) * WHEEL_RADIUS:.1f}",
            "y": f"{math.sin(angle) * WHEEL_RADIUS:.1f}",
        })
    return nodes


GENDER_BANNERS = [
    {"gender": "masculino", "label": "Hombre", "field": "banner_hombre", "placeholder": "foto — hombre"},
    {"gender": "femenino", "label": "Mujer", "field": "banner_mujer", "placeholder": "foto — mujer"},
    {"gender": "unisex", "label": "Unisex", "field": "banner_unisex", "placeholder": "foto — unisex"},
]
