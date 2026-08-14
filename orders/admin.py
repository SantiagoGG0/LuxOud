from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from luxoud.admin_utils import ThousandsFormattedAdminMixin

from .models import Order, OrderItem


def money(value):
    return f"${value:,.0f}".replace(",", ".")


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    fields = ("product", "brand_name", "product_name", "size", "qty", "unit_price_display", "line_total_display")
    readonly_fields = ("brand_name", "product_name", "size", "qty", "unit_price_display", "line_total_display")
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False

    @admin.display(description="precio unitario")
    def unit_price_display(self, obj):
        return money(obj.unit_price)

    @admin.display(description="total línea")
    def line_total_display(self, obj):
        return money(obj.line_total)


@admin.register(Order)
class OrderAdmin(ThousandsFormattedAdminMixin, SimpleHistoryAdmin):
    list_display = ("id", "status", "total_display", "item_count", "created_at", "updated_at")
    list_filter = ("status", "created_at")
    search_fields = ("id", "session_key")
    readonly_fields = ("session_key", "total", "created_at", "updated_at")
    inlines = [OrderItemInline]

    @admin.display(description="total")
    def total_display(self, obj):
        return money(obj.total)

    @admin.display(description="artículos")
    def item_count(self, obj):
        return obj.items.count()
