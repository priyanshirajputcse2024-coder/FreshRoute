from django.contrib import admin
from .models import ActivityLog, Category, FreshnessEstimate, Product


admin.site.site_header = "FreshRoute Admin"
admin.site.site_title = "FreshRoute Admin"
admin.site.index_title = "Grocery inventory management"


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "category",
        "price",
        "quantity",
        "expiry_date",
        "discount_percent",
    )
    list_editable = ("quantity", "discount_percent")
    list_filter = ("category", "expiry_date")
    search_fields = ("name", "category")
    date_hierarchy = "expiry_date"
    ordering = ("expiry_date", "name")
    readonly_fields = ("created_at", "updated_at")
    fieldsets = (
        ("Product details", {"fields": ("name", "category")}),
        ("Stock and pricing", {"fields": ("price", "quantity", "discount_percent", "is_active")}),
        ("Storage conditions", {"fields": ("storage_type", "ambient_temp_c")}),
        ("Expiry", {"fields": ("expiry_date",)}),
        ("Record timestamps", {"fields": ("created_at", "updated_at")}),
    )


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "default_storage_type", "default_shelf_life_days")
    search_fields = ("name", "slug")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(FreshnessEstimate)
class FreshnessEstimateAdmin(admin.ModelAdmin):
    list_display = (
        "product_name",
        "category_name",
        "freshness_score",
        "suggested_discount_pct",
        "created_at",
    )
    list_filter = ("category_name", "created_at")
    search_fields = ("product_name", "category_name")
    readonly_fields = [field.name for field in FreshnessEstimate._meta.fields]


@admin.register(ActivityLog)
class ActivityLogAdmin(admin.ModelAdmin):
    list_display = (
        "created_at",
        "action_type",
        "product_name",
        "action_label",
        "discount_pct",
        "is_reverted",
    )
    list_filter = ("action_type", "is_reverted", "status_label", "created_at")
    search_fields = ("product_name", "action_label")
    readonly_fields = [field.name for field in ActivityLog._meta.fields]
