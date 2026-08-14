from django.contrib import admin
from django.utils.html import format_html
from simple_history.admin import SimpleHistoryAdmin

from .models import HeroCarouselItem, SiteSettings


@admin.register(SiteSettings)
class SiteSettingsAdmin(SimpleHistoryAdmin):
    fieldsets = (
        ("Contacto", {"fields": ("whatsapp_number", "instagram_handle")}),
        ("Banner superior", {"fields": ("banner_text",), "description": "Franja simple e informativa arriba de todo el sitio. Déjalo vacío para ocultarla."}),
        ("Inicio", {"fields": ("show_trust_strip", "hero_video", "hero_background_image")}),
        ("Banners por género", {"fields": ("banner_hombre", "banner_mujer", "banner_unisex")}),
        ("Contacto — foto", {"fields": ("contact_atmosphere_image",)}),
    )

    def has_add_permission(self, request):
        return not SiteSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False

    def changelist_view(self, request, extra_context=None):
        obj = SiteSettings.load()
        from django.shortcuts import redirect
        from django.urls import reverse

        return redirect(reverse("admin:siteconfig_sitesettings_change", args=[obj.pk]))


@admin.register(HeroCarouselItem)
class HeroCarouselItemAdmin(admin.ModelAdmin):
    list_display = ("label", "thumbnail", "bg_color", "glow_color", "product", "order")
    list_editable = ("order",)
    autocomplete_fields = ("product",)
    fields = ("label", "image", "bg_color", "glow_color", "product", "order")
    ordering = ("order", "id")

    @admin.display(description="foto")
    def thumbnail(self, obj):
        if not obj.image:
            return "—"
        return format_html('<img src="{}" style="height:40px;width:auto;object-fit:contain">', obj.image.url)
