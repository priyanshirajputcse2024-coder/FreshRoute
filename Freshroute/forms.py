from datetime import timedelta
from decimal import Decimal

from django import forms
from django.utils import timezone

from .models import Category, Product, StorageType


class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = (
            "name",
            "category",
            "price",
            "quantity",
            "expiry_date",
            "storage_type",
            "ambient_temp_c",
            "is_active",
        )
        widgets = {
            "name": forms.TextInput(attrs={"class": "glass-input", "placeholder": "Product name"}),
            "category": forms.Select(attrs={"class": "glass-select"}),
            "price": forms.NumberInput(attrs={"class": "glass-input", "min": "0.01", "step": "0.01"}),
            "quantity": forms.NumberInput(attrs={"class": "glass-input", "min": "0", "step": "1"}),
            "expiry_date": forms.DateInput(attrs={"class": "glass-input", "type": "date"}),
            "storage_type": forms.Select(attrs={"class": "glass-select"}),
            "ambient_temp_c": forms.NumberInput(
                attrs={"class": "glass-input", "min": "-30", "max": "60", "step": "0.1"}
            ),
            "is_active": forms.CheckboxInput(attrs={"class": "glass-checkbox"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.instance.pk and "storage_type" not in self.initial:
            category_id = self.initial.get("category")
            category = Category.objects.filter(pk=category_id).first() if category_id else None
            category = category or Category.objects.first()
            if category:
                self.initial["storage_type"] = category.default_storage_type


class FreshnessEstimateForm(forms.Form):
    product = forms.ModelChoiceField(
        queryset=Product.objects.filter(is_active=True),
        required=False,
        empty_label="Standalone estimate",
        widget=forms.Select(attrs={"class": "glass-select"}),
    )
    product_name = forms.CharField(
        max_length=120,
        widget=forms.TextInput(attrs={"class": "glass-input", "placeholder": "e.g. Curd 500g"}),
    )
    category = forms.ChoiceField(widget=forms.Select(attrs={"class": "glass-select"}))
    storage = forms.ChoiceField(
        choices=StorageType.choices,
        widget=forms.Select(attrs={"class": "glass-select"}),
    )
    expiry_date = forms.DateField(
        widget=forms.DateInput(attrs={"class": "glass-input", "type": "date"})
    )
    price = forms.DecimalField(
        min_value=Decimal("0.01"),
        max_digits=10,
        decimal_places=2,
        widget=forms.NumberInput(
            attrs={"class": "glass-input", "min": "0.01", "step": "0.01"}
        ),
    )
    ambient_temp = forms.DecimalField(
        min_value=Decimal("-30"),
        max_value=Decimal("60"),
        max_digits=4,
        decimal_places=1,
        initial=Decimal("24.0"),
        widget=forms.NumberInput(attrs={"class": "glass-input", "min": "-30", "max": "60", "step": "0.1"}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].choices = [
            (category.name, category.name) for category in Category.objects.all()
        ]
        if not self.is_bound:
            self.initial.setdefault("expiry_date", timezone.localdate() + timedelta(days=3))

    def clean_product(self):
        product = self.cleaned_data.get("product")
        if product and not product.is_active:
            raise forms.ValidationError("Choose an active inventory product.")
        return product

    def clean(self):
        cleaned_data = super().clean()
        product = cleaned_data.get("product")
        if product and not cleaned_data.get("product_name"):
            cleaned_data["product_name"] = product.name
        return cleaned_data
