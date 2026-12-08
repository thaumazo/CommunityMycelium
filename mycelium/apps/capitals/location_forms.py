from django import forms

from apps.capitals.models import Capital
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
        if self.instance.pk:
            self.fields["capitals"].initial = [
                lc.capital.id for lc in self.instance.location_capital_relationships.all()
            ]

    def save_capitals(self, location):
        selected_capitals = self.cleaned_data.get("capitals", [])
        LocationCapital.objects.filter(location=location).delete()
        for capital in selected_capitals:
            LocationCapital.objects.get_or_create(location=location, capital=capital)
