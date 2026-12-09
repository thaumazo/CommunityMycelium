from django import forms

from apps.capitals.models import Capital
from apps.core.activation import is_capitals_active
from apps.projects.models import ProjectCapitalIn, ProjectCapitalOut


class ProjectCapitalsFormMixin(forms.Form):
    capitals_in = forms.ModelMultipleChoiceField(
        queryset=Capital.objects.all(),
        widget=forms.CheckboxSelectMultiple(attrs={"class": "w-full"}),
        required=False,
        label="Capitals In",
        help_text="Select capitals that this move takes in or uses",
    )

    capitals_out = forms.ModelMultipleChoiceField(
        queryset=Capital.objects.all(),
        widget=forms.CheckboxSelectMultiple(attrs={"class": "w-full"}),
        required=False,
        label="Capitals Out",
        help_text="Select capitals that this move produces or outputs",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not is_capitals_active():
            self.fields.pop("capitals_in")
            self.fields.pop("capitals_out")
            return
        if self.instance.pk:
            self.fields["capitals_in"].initial = [
                pc.capital.id for pc in self.instance.project_capital_in_relationships.all()
            ]
            self.fields["capitals_out"].initial = [
                pc.capital.id for pc in self.instance.project_capital_out_relationships.all()
            ]

    def save_capitals(self, project):
        if "capitals_in" not in self.fields or not is_capitals_active():
            return
        for field_name, model in (
            ("capitals_in", ProjectCapitalIn),
            ("capitals_out", ProjectCapitalOut),
        ):
            selected = set(self.cleaned_data.get(field_name, []))
            existing = {
                relation.capital
                for relation in model.objects.filter(project=project).select_related("capital")
            }
            to_remove = existing - selected
            if to_remove:
                model.objects.filter(project=project, capital__in=to_remove).delete()
            for capital in selected - existing:
                model.objects.create(project=project, capital=capital)
