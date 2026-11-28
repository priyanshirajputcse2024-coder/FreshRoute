from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from math import floor
from typing import Optional

from django.utils import timezone

from Freshroute.models import Product, StorageType


CENT = Decimal("0.01")
STORAGE_OPTIMAL_TEMPERATURE = {
    StorageType.REFRIGERATED: Decimal("4"),
    StorageType.CHILLED: Decimal("4"),
    StorageType.ROOM_TEMP: Decimal("22"),
    StorageType.DRY_PANTRY: Decimal("20"),
}
STORAGE_EXPOSURE = {
    StorageType.REFRIGERATED: Decimal("0.15"),
    StorageType.CHILLED: Decimal("0.25"),
    StorageType.ROOM_TEMP: Decimal("1.00"),
    StorageType.DRY_PANTRY: Decimal("0.50"),
}
CATEGORY_TEMPERATURE_SENSITIVITY = {
    "dairy": Decimal("0.045"),
    "fruits & vegetables": Decimal("0.035"),
    "bakery": Decimal("0.025"),
    "beverages": Decimal("0.012"),
    "grocery": Decimal("0.008"),
}


@dataclass(frozen=True)
class FreshnessResult:
    raw_days_remaining: int
    effective_days_left: int
    freshness_score: int
    status: str
    status_label: str
    suggested_discount_pct: Decimal
    recommended_price: Decimal
    recommendation_note: str


def _temperature_decay_factor(product: Product) -> Decimal:
    storage_type = product.storage_type or StorageType.ROOM_TEMP
    optimal_temperature = STORAGE_OPTIMAL_TEMPERATURE.get(
        storage_type,
        STORAGE_OPTIMAL_TEMPERATURE[StorageType.ROOM_TEMP],
    )
    exposure = STORAGE_EXPOSURE.get(storage_type, Decimal("1.00"))
    category_name = product.category.name.lower() if product.category_id else "grocery"
    sensitivity = CATEGORY_TEMPERATURE_SENSITIVITY.get(category_name, Decimal("0.015"))
    temperature = Decimal(str(product.ambient_temp_c or 0))
    excess_temperature = max(Decimal("0"), temperature - optimal_temperature)
    return Decimal("1") + excess_temperature * sensitivity * exposure


def calculate_freshness(
    product: Product,
    today: Optional[date] = None,
) -> FreshnessResult:
    """Calculate an expiry-aware freshness and markdown recommendation."""
    current_date = today or timezone.localdate()
    raw_days = (product.expiry_date - current_date).days
    decay_factor = _temperature_decay_factor(product)
    effective_days = floor(Decimal(raw_days).__truediv__(decay_factor))

    shelf_life = product.category.default_shelf_life_days if product.category_id else 7
    if raw_days < 0:
        score = 0
        status = "expired"
        status_label = "Expired"
    else:
        score = min(100, max(0, round(max(effective_days, 0) * 100 / shelf_life)))
        if score >= 75:
            status, status_label = "fresh", "Fresh"
        elif score >= 50:
            status, status_label = "good", "Good"
        elif score >= 25:
            status, status_label = "near", "Near Expiry"
        else:
            status, status_label = "critical", "Critical"

    discounts = {
        "fresh": Decimal("0"),
        "good": Decimal("10"),
        "near": Decimal("25"),
        "critical": Decimal("45"),
        "expired": Decimal("0"),
    }
    discount_pct = discounts[status]
    original_price = Decimal(str(product.price or 0))
    recommended_price = (original_price * (Decimal("100") - discount_pct) / 100).quantize(
        CENT,
        rounding=ROUND_HALF_UP,
    )

    if status == "expired":
        note = "The item is past its expiry date. Remove it from sale and review disposal."
    elif status == "critical":
        note = (
            f"Apply a {discount_pct}% same-day markdown and prioritize this item. "
            "Its adjusted shelf-life is very short."
        )
    elif status == "near":
        note = (
            f"Apply a {discount_pct}% markdown and place this item prominently "
            "to encourage sale before expiry."
        )
    elif status == "good":
        note = (
            f"A {discount_pct}% promotional markdown can improve sell-through "
            "while the item is still in good condition."
        )
    else:
        note = "Maintain the recommended storage conditions and sell at the regular price."

    return FreshnessResult(
        raw_days_remaining=raw_days,
        effective_days_left=effective_days,
        freshness_score=score,
        status=status,
        status_label=status_label,
        suggested_discount_pct=discount_pct,
        recommended_price=recommended_price,
        recommendation_note=note,
    )
