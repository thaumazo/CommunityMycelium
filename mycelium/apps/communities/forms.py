from django import forms
from django.contrib.auth import get_user_model
from .models import Community
from apps.locations.models import Location
from apps.locations.integration import LocationFieldsMixin
from apps.bioregions.models import Bioregion
from apps.bioregions.utils import get_visible_bioregion_queryset
from apps.bioregions.integration import BioregionFieldsMixin
from apps.users.utils import get_visible_user_queryset

User = get_user_model()


class CommunityForm(LocationFieldsMixin, BioregionFieldsMixin, forms.ModelForm):
    picture = forms.ImageField(
        required=False,
        label="Representative Image",
        help_text="Upload an image representing this community (will be automatically resized)",
    )
    
    view_members = forms.BooleanField(
        required=False,
        initial=False,
        label="View Members",
        help_text="Check if authenticated members can view this community.",
    )

    view_public = forms.BooleanField(
        required=False,
        initial=False,
        label="View Public",
        help_text="Check if public (unauthenticated) users can view this community.",
    )

    primary_location = forms.ModelChoiceField(
        queryset=Location.objects.all().order_by("title"),
        required=False,
        label="Primary Location",
        help_text="Primary map location for this community",
    )

    locations = forms.ModelMultipleChoiceField(
        queryset=Location.objects.all().order_by("title"),
        widget=forms.CheckboxSelectMultiple(attrs={"class": "w-full"}),
        required=False,
        label="Locations",
        help_text="Locations connected to this community",
    )
    
    class Meta:
        model = Community
        fields = [
            "title",
            "description",
            "members",
            "owners",
            "admins",
            "bioregions",
            "primary_location",
            "locations",
            "url",
            "picture",
            "view_members",
            "view_public",
        ]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 4}),
            "members": forms.CheckboxSelectMultiple(attrs={"class": "w-full"}),
            "owners": forms.CheckboxSelectMultiple(attrs={"class": "w-full"}),
            "admins": forms.CheckboxSelectMultiple(attrs={"class": "w-full"}),
            "bioregions": forms.CheckboxSelectMultiple(attrs={"class": "w-full"}),
            "url": forms.Textarea(attrs={"rows": 1}),
        }

    def __init__(self, *args, current_user=None, **kwargs):
        super().__init__(*args, **kwargs)

        if "bioregions" in self.fields:
            visible_bioregions = get_visible_bioregion_queryset(current_user)
            if self.instance.pk:
                visible_bioregions = visible_bioregions | Bioregion.objects.filter(
                    pk__in=self.instance.bioregions.values_list("pk", flat=True)
                )
            self.fields["bioregions"].queryset = visible_bioregions.distinct()

        visible_users = get_visible_user_queryset(current_user)
        for field_name in ("owners", "admins", "members"):
            field_users = visible_users
            if self.instance.pk:
                field_users = field_users | User.objects.filter(
                    pk__in=getattr(self.instance, field_name).values_list("pk", flat=True)
                )
            self.fields[field_name].queryset = field_users.distinct()

    def clean(self):
        cleaned = super().clean()
        primary_location = cleaned.get("primary_location")
        locations = cleaned.get("locations")
        if primary_location and locations is not None and primary_location not in locations:
            cleaned["locations"] = locations | Location.objects.filter(pk=primary_location.pk)
        return cleaned

    def save(self, commit=True):
        community = super().save(commit=commit)
        if commit:
            primary_location = self.cleaned_data.get("primary_location")
            if primary_location:
                community.locations.add(primary_location)
        return community
