from django import template

register = template.Library()


@register.filter
def mul(value, factor):
    try:
        return int(round(float(value) * float(factor)))
    except (TypeError, ValueError):
        return ""


@register.filter
def cop(value):
    """Format an integer COP amount like $215.000"""
    try:
        value = int(round(float(value)))
    except (TypeError, ValueError):
        return value
    return "$" + f"{value:,}".replace(",", ".")


@register.filter
def get_item(mapping, key):
    try:
        return mapping.get(key)
    except AttributeError:
        return None


@register.filter
def split(value, sep=","):
    return value.split(sep)
