import csv
from datetime import timedelta
from decimal import Decimal

from django.contrib import messages
from django.db import transaction
from django.db.models import Avg, Count, DecimalField, ExpressionWrapper, F, Q, Sum
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.timesince import timesince
from django.views.decorators.http import require_POST

from .forms import FreshnessEstimateForm, ProductForm
from .models import ActivityLog, Category, FreshnessEstimate, Product
from .services.freshness_ai import FreshnessResult, calculate_freshness


CENT = Decimal("0.01")
CRITICAL_STATUS_LABELS = ("Near Expiry", "Critical", "Expired")
STOCK_VALUE_EXPRESSION = ExpressionWrapper(
    F("price") * F("quantity"),
    output_field=DecimalField(max_digits=18, decimal_places=2),
)


def _format_money(value):
    return (value or Decimal("0.00")).quantize(CENT)


def _freshness_key(status_label):
    return {
        "Fresh": "fresh",
        "Good": "good",
        "Near Expiry": "near",
        "Critical": "critical",
        "Expired": "expired",
    }.get(status_label, "good")


def _remaining_label(result: FreshnessResult) -> str:
    if result.raw_days_remaining < 0:
        days = abs(result.raw_days_remaining)
        return f"Expired {days} day{'s' if days != 1 else ''} ago"
    if result.effective_days_left == 0:
        return "Expires today"
    return f"{result.effective_days_left} day{'s' if result.effective_days_left != 1 else ''}"


def _write_csv(filename, headings, rows):
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    response.write("\ufeff")
    writer = csv.writer(response)
    writer.writerow(headings)
    writer.writerows(rows)
    return response


def _safe_csv_cell(value):
    text = str(value if value is not None else "")
    if text.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + text
    return text


def _inventory_queryset(request):
    products = Product.objects.filter(is_active=True).select_related("category")
    query = request.GET.get("q", "").strip()
    category_slug = request.GET.get("category", "").strip()
    status = request.GET.get("status", "").strip()

    if query:
        products = products.filter(
            Q(name__icontains=query) | Q(category__name__icontains=query)
        )
    if category_slug and category_slug != "all":
        products = products.filter(category__slug=category_slug)

    products = list(products)
    for product in products:
        product.freshness_result = calculate_freshness(product)

    if status and status != "all":
        products = [
            product
            for product in products
            if product.freshness_result.status == status
        ]
    return products


def _log_inventory_action(product, action_label):
    result = calculate_freshness(product)
    ActivityLog.objects.create(
        action_type=ActivityLog.ActionType.INVENTORY,
        product=product,
        product_name=product.name,
        action_label=action_label,
        remaining_label=_remaining_label(result),
        status_label=result.status_label,
        original_price=product.price,
        final_price=product.price,
    )


def _recent_estimates():
    return FreshnessEstimate.objects.select_related("product")[:5]


def index(request):
    return Dashboard(request)


def Dashboard(request):
    today = timezone.localdate()
    active_products = Product.objects.filter(is_active=True).select_related("category")
    stats = Product.objects.filter(is_active=True).aggregate(
        product_count=Count("pk", filter=Q(quantity__gt=0)),
        expiring_count=Count(
            "pk",
            filter=Q(quantity__gt=0, expiry_date__gte=today, expiry_date__lte=today + timedelta(days=7)),
        ),
        stock_value_at_risk=Sum(
            STOCK_VALUE_EXPRESSION,
            filter=Q(quantity__gt=0, expiry_date__gte=today, expiry_date__lte=today + timedelta(days=7)),
        ),
    )

    freshness_counts = {key: 0 for key in ("fresh", "good", "near", "critical", "expired")}
    discount_recommendations = []
    stock_products = active_products.filter(quantity__gt=0)
    for product in stock_products:
        result = calculate_freshness(product)
        freshness_counts[result.status] += 1
        if result.suggested_discount_pct > 0 and product.discount_percent == 0:
            product.freshness_result = result
            discount_recommendations.append(product)

    total_stock_products = sum(freshness_counts.values())
    freshness_buckets = []
    status_labels = {
        "fresh": "Fresh",
        "good": "Good",
        "near": "Near Expiry",
        "critical": "Critical",
        "expired": "Expired",
    }
    for status, label in status_labels.items():
        count = freshness_counts[status]
        freshness_buckets.append(
            {
                "status": status,
                "label": label,
                "count": count,
                "percentage": round(count * 100 / total_stock_products) if total_stock_products else 0,
            }
        )

    recent_products = list(active_products.order_by("-updated_at", "expiry_date")[:8])
    for product in recent_products:
        product.freshness_result = calculate_freshness(product)

    context = {
        "product_count": stats["product_count"] or 0,
        "expiring_count": stats["expiring_count"] or 0,
        "discounts_available": len(discount_recommendations),
        "stock_value_at_risk": _format_money(stats["stock_value_at_risk"]),
        "freshness_counts": freshness_counts,
        "freshness_buckets": freshness_buckets,
        "discount_recommendations": discount_recommendations[:4],
        "recent_products": recent_products,
        "today": today,
    }
    return render(request, "dashboard.html", context)


def inventory(request):
    products = _inventory_queryset(request)
    today = timezone.localdate()
    stats = Product.objects.filter(is_active=True).aggregate(
        product_count=Count("pk"),
        expiring_count=Count(
            "pk",
            filter=Q(expiry_date__gte=today, expiry_date__lte=today + timedelta(days=7)),
        ),
        expired_count=Count("pk", filter=Q(expiry_date__lt=today)),
        inventory_value=Sum(STOCK_VALUE_EXPRESSION),
    )
    context = {
        "products": products,
        "categories": Category.objects.all(),
        "product_count": stats["product_count"] or 0,
        "expiring_count": stats["expiring_count"] or 0,
        "expired_count": stats["expired_count"] or 0,
        "inventory_value": _format_money(stats["inventory_value"]),
        "today": today,
        "filters": {
            "q": request.GET.get("q", ""),
            "category": request.GET.get("category", "all"),
            "status": request.GET.get("status", "all"),
        },
    }
    return render(request, "inventory.html", context)


def product_create(request):
    if request.method == "POST":
        form = ProductForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                product = form.save()
                _log_inventory_action(product, "Product added to inventory")
            messages.success(request, f"{product.name} was added to inventory.")
            return redirect("inventory")
    else:
        form = ProductForm()
    return render(
        request,
        "product_form.html",
        {"form": form, "page_title": "Add product", "submit_label": "Add product"},
    )


def product_update(request, product_id):
    product = get_object_or_404(Product, pk=product_id)
    if request.method == "POST":
        form = ProductForm(request.POST, instance=product)
        if form.is_valid():
            with transaction.atomic():
                product = form.save()
                _log_inventory_action(product, "Product details updated")
            messages.success(request, f"{product.name} was updated.")
            return redirect("inventory")
    else:
        form = ProductForm(instance=product)
    return render(
        request,
        "product_form.html",
        {"form": form, "page_title": "Edit product", "submit_label": "Save changes", "product": product},
    )


@require_POST
def product_delete(request, product_id):
    with transaction.atomic():
        product = get_object_or_404(
            Product.objects.select_for_update().select_related("category"),
            pk=product_id,
        )
        _log_inventory_action(product, "Product removed from inventory")
        name = product.name
        product.delete()
    messages.success(request, f"{name} was removed from inventory.")
    return redirect("inventory")


def inventory_export(request):
    products = _inventory_queryset(request)
    rows = []
    for product in products:
        result = product.freshness_result
        rows.append(
            [
                _safe_csv_cell(product.name),
                _safe_csv_cell(product.category.name),
                product.price,
                product.quantity,
                product.expiry_date.isoformat(),
                _safe_csv_cell(product.storage_type),
                product.ambient_temp_c,
                result.status_label,
                result.suggested_discount_pct,
                result.recommended_price,
            ]
        )
    return _write_csv(
        "freshroute-inventory.csv",
        (
            "Product",
            "Category",
            "Price (INR)",
            "Quantity",
            "Expiry date",
            "Storage type",
            "Ambient temperature (C)",
            "Freshness",
            "Recommended discount (%)",
            "Recommended price (INR)",
        ),
        rows,
    )


@require_POST
def apply_recommended_discounts(request):
    selected_ids = request.POST.getlist("product_ids")
    products = Product.objects.select_for_update().filter(
        is_active=True,
        quantity__gt=0,
        discount_percent=0,
    ).select_related("category")
    if not request.POST.get("apply_all"):
        products = products.filter(pk__in=selected_ids)

    applied_count = 0
    with transaction.atomic():
        for product in products:
            result = calculate_freshness(product)
            if result.suggested_discount_pct <= 0:
                continue
            original_price = product.price
            product.price = result.recommended_price
            product.discount_percent = result.suggested_discount_pct
            product.save(update_fields=["price", "discount_percent", "updated_at"])
            ActivityLog.objects.create(
                action_type=ActivityLog.ActionType.DISCOUNT,
                product=product,
                product_name=product.name,
                action_label=f"{result.suggested_discount_pct}% discount applied",
                remaining_label=_remaining_label(result),
                status_label=result.status_label,
                discount_pct=result.suggested_discount_pct,
                original_price=original_price,
                final_price=product.price,
            )
            applied_count += 1

    if applied_count:
        messages.success(request, f"Recommended discounts applied to {applied_count} product(s).")
    else:
        messages.info(request, "No selected products need a new recommended discount.")
    destination = "inventory" if request.POST.get("return_to") == "inventory" else "Dashboard"
    return redirect(destination)


def self_estimator(request):
    estimate = None
    result = None
    if request.method == "POST":
        form = FreshnessEstimateForm(request.POST)
        if form.is_valid():
            data = form.cleaned_data
            category = Category.objects.get(name=data["category"])
            product = data.get("product")
            estimate_result = calculate_freshness(
                Product(
                    category=category,
                    expiry_date=data["expiry_date"],
                    storage_type=data["storage"],
                    ambient_temp_c=data["ambient_temp"],
                    price=data["price"],
                )
            )
            result = estimate_result
            with transaction.atomic():
                estimate = FreshnessEstimate.objects.create(
                    product=product,
                    product_name=data["product_name"],
                    category_name=category.name,
                    storage_type=data["storage"],
                    expiry_date=data["expiry_date"],
                    ambient_temp_c=data["ambient_temp"],
                    original_price=data["price"],
                    freshness_score=estimate_result.freshness_score,
                    effective_days_left=estimate_result.effective_days_left,
                    suggested_discount_pct=estimate_result.suggested_discount_pct,
                    recommended_price=estimate_result.recommended_price,
                    recommendation_note=estimate_result.recommendation_note,
                )
                ActivityLog.objects.create(
                    action_type=ActivityLog.ActionType.ESTIMATE,
                    product=product,
                    product_name=data["product_name"],
                    action_label="Freshness estimate created",
                    remaining_label=_remaining_label(estimate_result),
                    status_label=estimate_result.status_label,
                    discount_pct=estimate_result.suggested_discount_pct,
                    original_price=data["price"],
                    final_price=estimate_result.recommended_price,
                )
            if _wants_json(request):
                return JsonResponse({"success": True, "estimate": _estimate_payload(estimate)})
        elif _wants_json(request):
            errors = {
                field: [str(error) for error in field_errors]
                for field, field_errors in form.errors.items()
            }
            return JsonResponse({"success": False, "errors": errors}, status=400)
    else:
        form = FreshnessEstimateForm()

    return render(
        request,
        "estimator.html",
        {
            "form": form,
            "estimate": estimate,
            "result": result,
            "recent_estimates": _recent_estimates(),
            "categories": Category.objects.all(),
            "storage_choices": Product._meta.get_field("storage_type").choices,
        },
    )


def _wants_json(request):
    return (
        request.headers.get("x-requested-with") == "XMLHttpRequest"
        or "application/json" in request.headers.get("accept", "").lower()
    )


def _estimate_payload(estimate):
    raw_days = (estimate.expiry_date - timezone.localdate()).days
    if raw_days < 0:
        status_label = "Expired"
    elif estimate.freshness_score >= 75:
        status_label = "Fresh"
    elif estimate.freshness_score >= 50:
        status_label = "Good"
    elif estimate.freshness_score >= 25:
        status_label = "Near Expiry"
    else:
        status_label = "Critical"
    return {
        "id": estimate.pk,
        "product_name": estimate.product_name,
        "category": estimate.category_name,
        "storage_type": estimate.storage_type,
        "freshness_score": estimate.freshness_score,
        "status": _freshness_key(status_label),
        "status_label": status_label,
        "raw_days_remaining": raw_days,
        "effective_days_left": estimate.effective_days_left,
        "suggested_discount_pct": str(estimate.suggested_discount_pct),
        "original_price": str(estimate.original_price),
        "recommended_price": str(estimate.recommended_price),
        "recommendation_note": estimate.recommendation_note,
    }


def _history_queryset(request):
    entries = ActivityLog.objects.select_related("product")
    action_type = request.GET.get("action", "all")
    date_window = request.GET.get("window", "all")
    search = request.GET.get("q", "").strip()

    if action_type in ("discount", "estimate"):
        entries = entries.filter(action_type=action_type)
    elif action_type == "critical":
        entries = entries.filter(status_label__in=CRITICAL_STATUS_LABELS)
    if date_window == "today":
        entries = entries.filter(created_at__date=timezone.localdate())
    elif date_window == "7d":
        entries = entries.filter(created_at__date__gte=timezone.localdate() - timedelta(days=6))
    if search:
        entries = entries.filter(
            Q(product_name__icontains=search) | Q(action_label__icontains=search)
        )
    return entries


def History(request):
    entries = list(_history_queryset(request))
    now = timezone.now()
    for entry in entries:
        local_created = timezone.localtime(entry.created_at)
        entry.timestamp_short = local_created.strftime("%d/%m/%Y, %I:%M %p")
        entry.relative_time = f"{timesince(entry.created_at, now)} ago"
        entry.status_key = _freshness_key(entry.status_label)
        entry.window_key = (
            "today"
            if timezone.localdate(entry.created_at) == timezone.localdate()
            else "7d"
            if timezone.localdate(entry.created_at) >= timezone.localdate() - timedelta(days=6)
            else "all"
        )

    aggregate = _history_queryset(request).aggregate(
        total_actions=Count("pk"),
        revenue_recovered=Sum(
            ExpressionWrapper(
                F("original_price") - F("final_price"),
                output_field=DecimalField(max_digits=12, decimal_places=2),
            ),
            filter=Q(action_type=ActivityLog.ActionType.DISCOUNT, is_reverted=False),
        ),
        average_markdown=Avg(
            "discount_pct",
            filter=Q(action_type=ActivityLog.ActionType.DISCOUNT, is_reverted=False),
        ),
        waste_prevented=Count(
            "pk",
            filter=Q(action_type=ActivityLog.ActionType.DISCOUNT, is_reverted=False),
        ),
    )
    return render(
        request,
        "history.html",
        {
            "history_items": entries,
            "history_filters": {
                "action": request.GET.get("action", "all"),
                "window": request.GET.get("window", "all"),
                "q": request.GET.get("q", ""),
            },
            "total_actions": aggregate["total_actions"] or 0,
            "revenue_recovered": _format_money(aggregate["revenue_recovered"]),
            "average_markdown": (aggregate["average_markdown"] or Decimal("0")).quantize(
                Decimal("1")
            ),
            "waste_prevented": aggregate["waste_prevented"] or 0,
        },
    )


@require_POST
def history_revert(request, entry_id):
    with transaction.atomic():
        entry = get_object_or_404(
            ActivityLog.objects.select_for_update(),
            pk=entry_id,
            action_type=ActivityLog.ActionType.DISCOUNT,
        )
        if entry.is_reverted:
            messages.info(request, "That discount has already been reverted.")
            return redirect("History")
        if not entry.product_id:
            messages.error(request, "This product no longer exists, so its price cannot be restored.")
            return redirect("History")

        product = get_object_or_404(
            Product.objects.select_for_update(),
            pk=entry.product_id,
        )
        if product.price != entry.final_price:
            messages.error(request, "The product price has changed since this discount; it was not reverted.")
            return redirect("History")

        product.price = entry.original_price
        product.discount_percent = Decimal("0.00")
        product.save(update_fields=["price", "discount_percent", "updated_at"])
        entry.is_reverted = True
        entry.save(update_fields=["is_reverted"])
        ActivityLog.objects.create(
            action_type=ActivityLog.ActionType.REVERT,
            product=product,
            product_name=entry.product_name,
            action_label="Discount reverted",
            remaining_label=entry.remaining_label,
            status_label=entry.status_label,
            discount_pct=entry.discount_pct,
            original_price=entry.final_price,
            final_price=entry.original_price,
        )
    messages.success(request, f"Discount reverted for {entry.product_name}.")
    return redirect("History")


@require_POST
def history_clear(request):
    with transaction.atomic():
        ActivityLog.objects.exclude(
            action_type=ActivityLog.ActionType.DISCOUNT,
            is_reverted=False,
        ).delete()
    messages.success(request, "History cleared. Active discounts remain available to revert.")
    return redirect("History")


def history_export(request):
    entries = _history_queryset(request)
    rows = []
    for entry in entries:
        rows.append(
            [
                timezone.localtime(entry.created_at).isoformat(),
                _safe_csv_cell(entry.product_name),
                _safe_csv_cell(entry.action_type),
                _safe_csv_cell(entry.action_label),
                _safe_csv_cell(entry.remaining_label),
                _safe_csv_cell(entry.status_label),
                entry.discount_pct,
                entry.original_price,
                entry.final_price,
                "Yes" if entry.is_reverted else "No",
            ]
        )
    return _write_csv(
        "freshroute-history.csv",
        (
            "Timestamp",
            "Product",
            "Action type",
            "Action",
            "Remaining",
            "Status",
            "Discount (%)",
            "Price before (INR)",
            "Price after (INR)",
            "Reverted",
        ),
        rows,
    )
