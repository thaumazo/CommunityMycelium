from django import forms

from apps.capitals.models import Capital
from apps.core.activation import is_capitals_active
from apps.locations.models import LocationCapital


class LocationCapitalsFormMixin(forms.Form):
    capitals = forms.ModelMultipleChoiceField(
        queryset=Capital.objects.all(),
        widget=forms.CheckboxSelectMultiple(attrs={"class": "w-full"}),
        required=False,
        label="Relevant Capitals",
        help_text="Select capitals that are relevant to this location",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not is_capitals_active():
            self.fields.pop("capitals")
            return
        if self.instance.pk:
            self.fields["capitals"].initial = [
                lc.capital.id for lc in self.instance.location_capital_relationships.all()
            ]

    def save_capitals(self, location):
        if "capitals" not in self.fields or not is_capitals_active():
            return
        selected_capitals = self.cleaned_data.get("capitals", [])
        LocationCapital.objects.filter(location=location).delete()
        for capital in selected_capitals:
            LocationCapital.objects.get_or_create(location=location, capital=capital)
