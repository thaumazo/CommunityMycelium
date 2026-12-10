from django import forms
from .models import MoveStep, Project
from apps.capitals.project_forms import ProjectCapitalsFormMixin
from apps.locations.models import Location
from apps.locations.integration import LocationFieldsMixin
from apps.bioregions.models import Bioregion
from apps.bioregions.utils import get_visible_bioregion_queryset
from apps.bioregions.integration import BioregionFieldsMixin
from apps.users.utils import get_visible_user_queryset
from apps.commons.utils import get_selectable_commons_queryset
from django.contrib.auth import get_user_model

User = get_user_model()


class MoveStepForm(forms.ModelForm):
    class Meta:
        model = MoveStep
        fields = ["title", "description", "order", "requires_review"]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
            "order": forms.NumberInput(attrs={"min": 0}),
        }


class ProjectForm(ProjectCapitalsFormMixin, LocationFieldsMixin, BioregionFieldsMixin, forms.ModelForm):
    parent = forms.ModelMultipleChoiceField(
        queryset=Project.objects.none(),
        required=False,
        label="Parent Move",
        help_text="Optional parent moves. Leave blank for a top-level move.",
        widget=forms.MultipleHiddenInput,
    )

    time_precision = forms.ChoiceField(
        choices=Project.TIME_PRECISION_CHOICES,
        required=False,
        initial=Project.TIME_PRECISION_NONE,
        label="Time Precision",
        help_text="Whether this move happens at a single point in time or over a range.",
    )

    project_start_at = forms.DateTimeField(
        required=False,
        label="Project Start",
        help_text="Optional start date/time for this move.",
        widget=forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
        input_formats=["%Y-%m-%dT%H:%M"],
    )

    project_end_at = forms.DateTimeField(
        required=False,
        label="Project End",
        help_text="Optional end date/time for this move.",
        widget=forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
        input_formats=["%Y-%m-%dT%H:%M"],
    )

    view_members = forms.BooleanField(
        required=False,
        initial=False,
        label="View Members",
        help_text="Check if authenticated members can view this move.",
    )

    view_public = forms.BooleanField(
        required=False,
        initial=False,
        label="View Public",
        help_text="Check if public (unauthenticated) users can view this move.",
    )

    visible_to_commons = forms.ModelMultipleChoiceField(
        queryset=None,
        required=False,
        widget=forms.CheckboxSelectMultiple(attrs={"class": "w-full"}),
        label="Visible to Commons",
        help_text="Members of these commons can view this move, regardless of the flags above.",
    )
    
    primary_location = forms.ModelChoiceField(
        queryset=Location.objects.all().order_by("title"),
        required=False,
        label="Primary Location",
        help_text="Primary map location for this move",
    )

    locations = forms.ModelMultipleChoiceField(
        queryset=Location.objects.all().order_by("title"),
        widget=forms.CheckboxSelectMultiple(attrs={"class": "w-full"}),
        required=False,
        label="Locations",
        help_text="Locations connected to this move",
    )
    
    class Meta:
        model = Project
        fields = [
            "title",
            "description",
            "parent",
            "time_precision",
            "project_start_at",
            "project_end_at",
            "phase",
            "state",
            "members",
            "owners",
            "admins",
            "bioregions",
            "primary_location",
            "locations",
            "url",
            "view_members",
            "view_public",
            "visible_to_commons",
        ]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 4}),
            "phase": forms.Select(attrs={"class": "w-full"}),
            "state": forms.Select(attrs={"class": "w-full"}),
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
        for field_name in ("members", "owners", "admins"):
            field_users = visible_users
            if self.instance.pk:
                field_users = field_users | User.objects.filter(
                    pk__in=getattr(self.instance, field_name).values_list("pk", flat=True)
                )
            self.fields[field_name].queryset = field_users.distinct()

        self.fields["visible_to_commons"].queryset = get_selectable_commons_queryset(
            current_user, self.instance
        )

        selected_parent_ids = (
            self.data.getlist("parent")
            if self.is_bound
            else self.initial.get("parent", [])
        )
        if self.instance.pk:
            selected_parent_ids = list(self.instance.parents.values_list("pk", flat=True)) or selected_parent_ids
        parent_queryset = Project.objects.filter(pk__in=selected_parent_ids).order_by("title")
        if self.instance.pk:
            parent_queryset = parent_queryset.exclude(pk=self.instance.pk)
            self.fields["parent"].initial = self.instance.parents.all()
        self.fields["parent"].queryset = parent_queryset

    def clean(self):
        cleaned = super().clean()
        project_start_at = cleaned.get("project_start_at")
        project_end_at = cleaned.get("project_end_at")
        time_precision = cleaned.get("time_precision") or Project.TIME_PRECISION_NONE
        parents = cleaned.get("parent") or []
        primary_location = cleaned.get("primary_location")
        locations = cleaned.get("locations")

        visited = set()
        pending = list(parents)
        while pending and self.instance.pk:
            ancestor = pending.pop()
            if ancestor.pk == self.instance.pk:
                self.add_error("parent", "Parent relationship creates a cycle.")
                break
            if ancestor.pk not in visited:
                visited.add(ancestor.pk)
                pending.extend(ancestor.parents.all())

        if project_end_at and not project_start_at:
            self.add_error("project_start_at", "Project start is required when project end is set.")
        if project_start_at and project_end_at and project_end_at < project_start_at:
            self.add_error("project_end_at", "Project end must be after project start.")

        if time_precision == Project.TIME_PRECISION_POINT and project_end_at:
            self.add_error("project_end_at", "Point-in-time projects should not set an end time.")
        if time_precision == Project.TIME_PRECISION_RANGE and not project_end_at:
            self.add_error("project_end_at", "Range projects require an end time.")
        if time_precision == Project.TIME_PRECISION_NONE and (project_start_at or project_end_at):
            self.add_error("time_precision", "Set time precision to point or range when time fields are used.")

        if primary_location and locations is not None and primary_location not in locations:
            cleaned["locations"] = locations | Location.objects.filter(pk=primary_location.pk)

        return cleaned

    def save(self, commit=True):
        project = super().save(commit=False)
        
        # Explicitly handle view_members and view_public fields
        project.view_members = self.cleaned_data.get("view_members", False)
        project.view_public = self.cleaned_data.get("view_public", False)
        
        if commit:
            project.save()
            self.save_m2m()
            project.parents.set(self.cleaned_data.get("parent", []))

            primary_location = self.cleaned_data.get("primary_location")
            if primary_location:
                project.locations.add(primary_location)
            
            self.save_capitals(project)
        
        return project
