from siteconfig.models import SiteSettings

from .cart import Cart


def store_context(request):
    return {
        "cart": Cart(request),
        "site_settings": SiteSettings.load(),
    }
