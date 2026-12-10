from django import forms

from apps.core.activation import is_social_roles_active


class SocialRoleFieldsMixin:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not is_social_roles_active():
            self.fields.pop("user_socialroles", None)

    def clean(self):
        cleaned = super().clean()
        if not is_social_roles_active() and "user_socialroles" in self.data:
            raise forms.ValidationError("Social Roles is inactive; its selections cannot be changed.")
        return cleaned
