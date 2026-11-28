from decimal import Decimal

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone


class StorageType(models.TextChoices):
    REFRIGERATED = "Refrigerated", "Refrigerated"
    CHILLED = "Chilled (2–4°C)", "Chilled (2–4°C)"
    ROOM_TEMP = "Room Temp", "Room Temp"
    DRY_PANTRY = "Dry Pantry", "Dry Pantry"


class Category(models.Model):
    name = models.CharField(max_length=80, unique=True)
    slug = models.SlugField(max_length=90, unique=True)
    default_storage_type = models.CharField(
        max_length=24,
        choices=StorageType.choices,
        default=StorageType.ROOM_TEMP,
    )
    default_shelf_life_days = models.PositiveIntegerField(
        default=7,
        validators=[MinValueValidator(1)],
    )

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "categories"

    def __str__(self):
        return self.name


class Product(models.Model):
    name = models.CharField(max_length=120)
    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name="products",
    )
    price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    quantity = models.PositiveIntegerField(default=0)
    expiry_date = models.DateField()
    storage_type = models.CharField(
        max_length=24,
        choices=StorageType.choices,
        default=StorageType.REFRIGERATED,
    )
    ambient_temp_c = models.DecimalField(
        max_digits=4,
        decimal_places=1,
        default=Decimal("24.0"),
        validators=[MinValueValidator(Decimal("-30")), MaxValueValidator(Decimal("60"))],
    )
    is_active = models.BooleanField(default=True)
    discount_percent = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("100"))],
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["expiry_date", "name"]
        indexes = [
            models.Index(fields=["is_active", "expiry_date"]),
            models.Index(fields=["category", "is_active"]),
        ]

    def __str__(self):
        return self.name

    @property
    def days_remaining(self):
        return (self.expiry_date - timezone.localdate()).days

    @property
    def freshness_status(self):
        from .services.freshness_ai import calculate_freshness

        return calculate_freshness(self).status

    @property
    def recommended_discount_pct(self):
        from .services.freshness_ai import calculate_freshness

        return calculate_freshness(self).suggested_discount_pct

    @property
    def discounted_price(self):
        from .services.freshness_ai import calculate_freshness

        return calculate_freshness(self).recommended_price

    @property
    def freshness_status_label(self):
        from .services.freshness_ai import calculate_freshness

        return calculate_freshness(self).status_label


class FreshnessEstimate(models.Model):
    product = models.ForeignKey(
        Product,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="estimates",
    )
    product_name = models.CharField(max_length=120)
    category_name = models.CharField(max_length=80)
    storage_type = models.CharField(max_length=24, choices=StorageType.choices)
    expiry_date = models.DateField()
    ambient_temp_c = models.DecimalField(max_digits=4, decimal_places=1)
    original_price = models.DecimalField(max_digits=10, decimal_places=2)
    freshness_score = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(0), MaxValueValidator(100)]
    )
    effective_days_left = models.IntegerField()
    suggested_discount_pct = models.DecimalField(max_digits=5, decimal_places=2)
    recommended_price = models.DecimalField(max_digits=10, decimal_places=2)
    recommendation_note = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.product_name} estimate"


class ActivityLog(models.Model):
    class ActionType(models.TextChoices):
        DISCOUNT = "discount", "Discount"
        ESTIMATE = "estimate", "Estimate"
        REVERT = "revert", "Revert"
        INVENTORY = "inventory", "Inventory"

    action_type = models.CharField(max_length=12, choices=ActionType.choices)
    product = models.ForeignKey(
        Product,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="activity_logs",
    )
    product_name = models.CharField(max_length=120)
    action_label = models.CharField(max_length=100)
    remaining_label = models.CharField(max_length=50, blank=True)
    status_label = models.CharField(max_length=40, blank=True)
    discount_pct = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0.00"))
    original_price = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    final_price = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    is_reverted = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["action_type", "created_at"]),
            models.Index(fields=["status_label", "created_at"]),
        ]

    def __str__(self):
        return f"{self.action_label}: {self.product_name}"
