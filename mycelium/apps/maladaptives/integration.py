from django import forms

from apps.core.activation import is_pitfalls_active


class PitfallFieldsMixin:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not is_pitfalls_active():
            self.fields.pop("user_maladaptives", None)

    def clean(self):
        cleaned = super().clean()
        if not is_pitfalls_active() and "user_maladaptives" in self.data:
            raise forms.ValidationError("Pitfalls is inactive; its selections cannot be changed.")
        return cleaned
