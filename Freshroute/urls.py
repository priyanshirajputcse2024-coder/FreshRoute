from django.urls import path

from . import views
from ai_engine.views import chatbot


urlpatterns = [
    path("", views.Dashboard, name="Dashboard"),
    path("chatbot/", chatbot, name="chatbot"),
    path("inventory/", views.inventory, name="inventory"),
    path("inventory/add/", views.product_create, name="product_create"),
    path("inventory/export.csv", views.inventory_export, name="inventory_export"),
    path(
        "inventory/apply-discounts/",
        views.apply_recommended_discounts,
        name="apply_recommended_discounts",
    ),
    path("inventory/<int:product_id>/edit/", views.product_update, name="product_update"),
    path("inventory/<int:product_id>/delete/", views.product_delete, name="product_delete"),
    path("self-estimator/", views.self_estimator, name="self_estimator"),
    path("History/", views.History, name="History"),
    path("History/export.csv", views.history_export, name="history_export"),
    path("History/clear/", views.history_clear, name="history_clear"),
    path("History/revert/<int:entry_id>/", views.history_revert, name="history_revert"),
]
