from datetime import date, timedelta
from decimal import Decimal

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from .models import ActivityLog, Category, Product, StorageType
from .services.freshness_ai import calculate_freshness


class FreshnessServiceTests(TestCase):
    def setUp(self):
        self.category, _ = Category.objects.get_or_create(
            name="Dairy",
            defaults={
                "slug": "dairy",
                "default_storage_type": StorageType.REFRIGERATED,
                "default_shelf_life_days": 10,
            },
        )
        self.category.default_shelf_life_days = 10
        self.category.save(update_fields=["default_shelf_life_days"])

    def make_product(self, days_remaining, ambient_temp_c=Decimal("4.0")):
        return Product(
            name="Fresh Milk",
            category=self.category,
            price=Decimal("100.00"),
            quantity=12,
            expiry_date=date(2026, 11, 28) + timedelta(days=days_remaining),
            storage_type=StorageType.REFRIGERATED,
            ambient_temp_c=ambient_temp_c,
        )

    def test_freshness_status_covers_all_expiry_tiers(self):
        today = date(2026, 11, 28)
        expected_statuses = {
            10: "fresh",
            6: "good",
            3: "near",
            1: "critical",
            -1: "expired",
        }

        for days_remaining, expected_status in expected_statuses.items():
            with self.subTest(days_remaining=days_remaining):
                result = calculate_freshness(
                    self.make_product(days_remaining),
                    today=today,
                )
                self.assertEqual(result.status, expected_status)

    def test_high_ambient_temperature_reduces_effective_shelf_life(self):
        today = date(2026, 11, 28)
        long_life_category = Category.objects.create(
            name="Long-life Dairy",
            slug="long-life-dairy",
            default_storage_type=StorageType.REFRIGERATED,
            default_shelf_life_days=30,
        )
        cold_product = self.make_product(20, Decimal("4.0"))
        warm_product = self.make_product(20, Decimal("40.0"))
        cold_product.category = long_life_category
        warm_product.category = long_life_category
        cold_result = calculate_freshness(
            cold_product,
            today=today,
        )
        warm_result = calculate_freshness(
            warm_product,
            today=today,
        )

        self.assertLess(warm_result.effective_days_left, cold_result.effective_days_left)
        self.assertLess(warm_result.freshness_score, cold_result.freshness_score)


class InventoryAndHistoryTests(TestCase):
    def setUp(self):
        self.category, _ = Category.objects.get_or_create(
            name="Dairy",
            defaults={
                "slug": "dairy",
                "default_storage_type": StorageType.REFRIGERATED,
                "default_shelf_life_days": 7,
            },
        )
        self.product = Product.objects.create(
            name="Fresh Milk",
            category=self.category,
            price=Decimal("100.00"),
            quantity=12,
            expiry_date=date.today() + timedelta(days=1),
            storage_type=StorageType.REFRIGERATED,
            ambient_temp_c=Decimal("4.0"),
        )

    def test_recommended_discount_can_be_applied_and_reverted_from_history(self):
        response = self.client.post(
            reverse("apply_recommended_discounts"),
            {"product_ids": [str(self.product.pk)], "return_to": "inventory"},
        )
        self.assertRedirects(response, reverse("inventory"))

        self.product.refresh_from_db()
        self.assertEqual(self.product.discount_percent, Decimal("45.00"))
        self.assertEqual(self.product.price, Decimal("55.00"))
        discount_entry = ActivityLog.objects.get(
            action_type=ActivityLog.ActionType.DISCOUNT,
            product=self.product,
        )

        response = self.client.post(reverse("history_revert", args=[discount_entry.pk]))
        self.assertRedirects(response, reverse("History"))
        self.product.refresh_from_db()
        discount_entry.refresh_from_db()

        self.assertEqual(self.product.price, Decimal("100.00"))
        self.assertEqual(self.product.discount_percent, Decimal("0.00"))
        self.assertTrue(discount_entry.is_reverted)
        self.assertTrue(
            ActivityLog.objects.filter(
                action_type=ActivityLog.ActionType.REVERT,
                product=self.product,
            ).exists()
        )

    def test_history_filters_and_csv_export_use_saved_activity(self):
        entry = ActivityLog.objects.create(
            action_type=ActivityLog.ActionType.DISCOUNT,
            product=self.product,
            product_name=self.product.name,
            action_label="25% discount applied",
            remaining_label="1 day",
            status_label="Critical",
            discount_pct=Decimal("25.00"),
            original_price=Decimal("100.00"),
            final_price=Decimal("75.00"),
        )

        response = self.client.get(
            reverse("History"),
            {"action": "discount", "window": "all", "q": "Milk"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.product.name)
        self.assertContains(response, "25% discount applied")

        response = self.client.get(
            reverse("history_export"),
            {"action": "discount", "window": "all", "q": "Milk"},
        )
        self.assertEqual(response["Content-Type"], "text/csv; charset=utf-8")
        self.assertIn(self.product.name, response.content.decode("utf-8-sig"))
        self.assertIn(str(entry.discount_pct), response.content.decode("utf-8-sig"))

    def test_inventory_csv_export_contains_product_and_recommendation(self):
        response = self.client.get(reverse("inventory_export"))

        self.assertEqual(response["Content-Type"], "text/csv; charset=utf-8")
        contents = response.content.decode("utf-8-sig")
        self.assertIn(self.product.name, contents)
        self.assertIn("Recommended discount (%)", contents)

    def test_estimator_json_post_saves_estimate_and_history(self):
        response = self.client.post(
            reverse("self_estimator"),
            {
                "product_name": "Test Milk",
                "category": self.category.name,
                "storage": StorageType.REFRIGERATED,
                "expiry_date": (date.today() + timedelta(days=1)).isoformat(),
                "price": "120.00",
                "ambient_temp": "4.0",
            },
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["success"])
        self.assertEqual(response.json()["estimate"]["product_name"], "Test Milk")
        self.assertEqual(response.json()["estimate"]["recommended_price"], "66.00")
        self.assertEqual(ActivityLog.objects.count(), 1)


class ProductAdminTests(TestCase):
    def setUp(self):
        self.category, _ = Category.objects.get_or_create(
            name="Dairy",
            defaults={
                "slug": "dairy",
                "default_storage_type": StorageType.REFRIGERATED,
                "default_shelf_life_days": 7,
            },
        )
        self.product = Product.objects.create(
            name="Fresh Milk",
            category=self.category,
            price=Decimal("45.00"),
            quantity=24,
            expiry_date=date.today() + timedelta(days=2),
            discount_percent=Decimal("25.00"),
        )

    def test_product_is_registered_with_inventory_controls(self):
        model_admin = admin.site._registry[Product]

        self.assertIn("quantity", model_admin.list_editable)
        self.assertIn("discount_percent", model_admin.list_editable)
        self.assertIn("expiry_date", model_admin.list_filter)

    def test_discount_must_be_a_percentage(self):
        self.product.discount_percent = Decimal("100.01")

        with self.assertRaises(ValidationError):
            self.product.full_clean()

    def test_admin_lists_saved_products(self):
        admin_user = get_user_model().objects.create_superuser(
            username="admin",
            email="admin@example.com",
            password="test-password",
        )
        self.client.force_login(admin_user)

        response = self.client.get(reverse("admin:Freshroute_product_changelist"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.product.name)
