from django import forms
from apps.bioregions.models import Bioregion
from apps.bioregions.utils import get_visible_bioregion_queryset
from apps.bioregions.integration import BioregionFieldsMixin
from apps.users.utils import get_visible_user_queryset
from apps.communities.models import Community
from apps.relationships.models import Relationship
from apps.socialroles.models import Socialrole
from apps.socialroles.integration import SocialRoleFieldsMixin
from apps.metacrisis_facets.models import Metacrisis_facet
from apps.metacrisis_facets.integration import MetacrisisFacetFieldsMixin
from apps.maladaptives.models import Maladaptive
from apps.maladaptives.integration import PitfallFieldsMixin
from apps.locations.models import Location
from apps.locations.integration import LocationFieldsMixin
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.models import Group
from django.utils.text import slugify

User = get_user_model()


class LoginForm(AuthenticationForm):
    username = forms.CharField(widget=forms.TextInput())
    password = forms.CharField(widget=forms.PasswordInput())


class RegisterForm(forms.ModelForm):
    full_name = forms.CharField(
        widget=forms.TextInput(),
        label="Full Name",
        help_text="Enter your full name.",
        required=True,
    )
    email = forms.EmailField(
        widget=forms.EmailInput(),
        help_text="Enter your email address.",
        required=True,
    )
    password = forms.CharField(
        widget=forms.PasswordInput(),
        min_length=8,
        help_text="Password must be at least 8 characters long.",
        required=True,
    )
    confirm_password = forms.CharField(
        widget=forms.PasswordInput(), label="Confirm Password", required=True
    )

    view_members = forms.BooleanField(
        required=False,
        initial=False,
        label="View Members",
        help_text="Allow viewing members.",
    )

    view_public = forms.BooleanField(
        required=False,
        initial=False,
        label="View Public",
        help_text="Allow viewing public content.",
    )

    ai_transcript_processing = forms.BooleanField(
        required=False,
        initial=False,
        label="AI Transcript Processing",
        help_text="Allow AI (like GPT in temporary mode) to analyze meeting transcripts to make connections between people and extract useful tasks.",
    )

    class Meta:
        model = User
        fields = ["username", "email", "full_name"]
        widgets = {
            "username": forms.TextInput(),
        }

    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get("password")
        confirm_password = cleaned_data.get("confirm_password")

        if password and confirm_password and password != confirm_password:
            raise forms.ValidationError("Passwords don't match")

        return cleaned_data

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data["password"])
        if commit:
            user.save()
            self.save_m2m()  # save many to many fields

        return user

class OnboardingForm(PitfallFieldsMixin, SocialRoleFieldsMixin, MetacrisisFacetFieldsMixin, BioregionFieldsMixin, forms.ModelForm):
    facet_fields = ("user_metacrisis_facets",)
    bioregion_fields = ("user_bioregions", "requested_bioregion_title", "requested_bioregion_description")
    requested_bioregion_title = forms.CharField(
        required=False,
        label="Request a new bioregion",
        help_text="An administrator will review this request before creating the bioregion.",
    )
    requested_bioregion_description = forms.CharField(
        required=False,
        label="Why this bioregion?",
        widget=forms.Textarea(attrs={"rows": 3}),
        help_text="Optional context to help an administrator understand the request.",
    )
    home_location_title = forms.CharField(
        required=False,
        label="Home location",
        help_text="A place name or description. This stays private during orientation.",
    )
    home_location_description = forms.CharField(
        required=False,
        label="Home location details",
        widget=forms.Textarea(attrs={"rows": 3}),
    )
    visible_to_commons = forms.ModelMultipleChoiceField(
        queryset=None,
        required=False,
        widget=forms.CheckboxSelectMultiple(attrs={"class": "w-full"}),
        label="Share this orientation with Commons",
        help_text="Optional. You can choose a Commons after joining it as well.",
    )

    class Meta:
        model = User
        fields = [
            "user_bioregions",
            "user_socialroles",
            "user_metacrisis_facets",
            "user_maladaptives",
        ]
        widgets = {
            "user_bioregions": forms.CheckboxSelectMultiple(attrs={"class": "w-full"}),
            "user_socialroles": forms.CheckboxSelectMultiple(attrs={"class": "w-full"}),
            "user_metacrisis_facets": forms.CheckboxSelectMultiple(attrs={"class": "w-full"}),
            "user_maladaptives": forms.CheckboxSelectMultiple(attrs={"class": "w-full"}),
        }

    def __init__(self, *args, current_user=None, **kwargs):
        super().__init__(*args, **kwargs)
        if "user_bioregions" in self.fields:
            self.fields["user_bioregions"].queryset = get_visible_bioregion_queryset(current_user).distinct().order_by("title")
        if "user_socialroles" in self.fields:
            self.fields["user_socialroles"].queryset = Socialrole.objects.all().order_by("title")
        if "user_metacrisis_facets" in self.fields:
            self.fields["user_metacrisis_facets"].queryset = Metacrisis_facet.objects.all().order_by("title")
        if "user_maladaptives" in self.fields:
            self.fields["user_maladaptives"].queryset = Maladaptive.objects.all().order_by("title")

        from apps.commons.utils import get_user_commons_queryset
        self.fields["visible_to_commons"].queryset = get_user_commons_queryset(current_user)


class UserForm(PitfallFieldsMixin, SocialRoleFieldsMixin, MetacrisisFacetFieldsMixin, LocationFieldsMixin, BioregionFieldsMixin, forms.ModelForm):
    facet_fields = ("user_metacrisis_facets",)
    locations_field = "user_locations"
    bioregion_fields = ("user_bioregions",)
    full_name = forms.CharField(
        widget=forms.TextInput(),
        label="Full Name",
        help_text="Enter your full name.",
        required=True,
    )
    email = forms.EmailField(
        widget=forms.EmailInput(),
        help_text="Enter your email address.",
        required=True,
    )

    user_location = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={"class": "w-full"}),
        label="Location",
    )

    invited_by = forms.ModelChoiceField(
        queryset=User.objects.all().order_by('full_name'),
        widget=forms.Select(attrs={"class": "w-full"}),
        required=False,
        label="Invited by",
    )

    invite_role = forms.ChoiceField(
        choices=User.INVITE_ROLE_CHOICES,
        required=False,
        label="Invite Role",
        help_text="Can Invite can generate invites. Can Approve can invite and approve registrations.",
    )

    primary_location = forms.ModelChoiceField(
        queryset=Location.objects.all().order_by("title"),
        widget=forms.Select(attrs={"class": "w-full"}),
        required=False,
        label="Primary Location",
    )

    user_locations = forms.ModelMultipleChoiceField(
        queryset=Location.objects.all().order_by("title"),
        widget=forms.CheckboxSelectMultiple(attrs={"class": "w-full"}),
        required=False,
        label="Locations",
    )

    user_bioregions = forms.ModelMultipleChoiceField(
        queryset=Bioregion.objects.all(),
        widget=forms.CheckboxSelectMultiple(attrs={"class": "w-full"}),
        required=False,
        label="Bioregions",
    )

    user_communities = forms.ModelMultipleChoiceField(
        queryset=Community.objects.all(),
        widget=forms.CheckboxSelectMultiple(attrs={"class": "w-full"}),
        required=False,
        label="Communities",
    )

    user_relationships = forms.ModelMultipleChoiceField(
        queryset=Relationship.objects.all(),
        widget=forms.CheckboxSelectMultiple(attrs={"class": "w-full"}),
        required=False,
        label="Relationships",
    )

    user_socialroles = forms.ModelMultipleChoiceField(
        queryset=Socialrole.objects.all(),
        widget=forms.CheckboxSelectMultiple(attrs={"class": "w-full"}),
        required=False,
        label="Social Roles",
    )

    user_metacrisis_facets = forms.ModelMultipleChoiceField(
        queryset=Metacrisis_facet.objects.all(),
        widget=forms.CheckboxSelectMultiple(attrs={"class": "w-full"}),
        required=False,
        label="Metacrisis Facets",
    )

    user_maladaptives = forms.ModelMultipleChoiceField(
        queryset=Maladaptive.objects.all(),
        widget=forms.CheckboxSelectMultiple(attrs={"class": "w-full"}),
        required=False,
        label="Maladaptive Schemas",
    )

    linked_in = forms.URLField(
        required=False,
        widget=forms.TextInput(attrs={"class": "w-full"}),
        label="LinkedIn URL",
    )

    alternate_deck = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={"class": "w-full", "placeholder": "moore"}),
        label="Alternate Deck",
        help_text="Optional deck subfolder name; it will be normalized to lowercase slug format.",
    )
    
    bio = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"class": "w-full", "rows": 4}),
        label="Biography",
        help_text="Tell us about yourself",
    )

    picture = forms.ImageField(
        required=False,
        label="Profile Picture",
        help_text="Upload a profile picture (will be automatically resized)",
    )

    # NEW: optional password fields (for admin create/edit)
    password = forms.CharField(
        widget=forms.PasswordInput(),
        required=False,
        label="Password (optional)",
        help_text="Leave blank to keep the existing password.",
        min_length=8,
    )
    confirm_password = forms.CharField(
        widget=forms.PasswordInput(),
        required=False,
        label="Confirm Password",
    )

    view_members = forms.BooleanField(
        required=False,
        initial=False,
        label="View Members",
        help_text="Allow viewing members.",
    )

    view_public = forms.BooleanField(
        required=False,
        initial=False,
        label="View Public",
        help_text="Allow viewing public content.",
    )

    ai_transcript_processing = forms.BooleanField(
        required=False,
        initial=False,
        label="AI Transcript Processing",
        help_text="Allow AI (like GPT in temporary mode) to analyze meeting transcripts to make connections between people and extract useful tasks.",
    )

    ai_processing_mode = forms.ChoiceField(
        choices=User.AI_PROCESSING_MODE_CHOICES,
        required=False,
        initial=User.AI_MODE_NONE,
        widget=forms.RadioSelect,
        label="AI processing",
    )

    ai_pollination = forms.BooleanField(
        required=False,
        initial=False,
        label="AI Pollination",
        help_text="Allow AI to find connections between this person's information and other people's moves, profiles, and regional metacrisis facets.",
    )

    website_theme = forms.ChoiceField(
        choices=User.WEBSITE_THEME_CHOICES,
        required=False,
        initial=User.WEBSITE_THEME_LIGHT,
        widget=forms.RadioSelect,
        label="Website theme",
    )

    visible_to_commons = forms.ModelMultipleChoiceField(
        queryset=None,
        required=False,
        widget=forms.CheckboxSelectMultiple(attrs={"class": "w-full"}),
        label="Visible to Commons",
        help_text="Members of these commons can view this profile, regardless of the flags above.",
    )

    class Meta:
        model = User
        fields = [
            "username",
            "email",
            "full_name",
            "user_location",
            "invited_by",
            "invite_role",
            "primary_location",
            "user_locations",
            "user_bioregions",
            "user_communities",
            "user_relationships",
            "user_socialroles",
            "user_metacrisis_facets",
            "user_maladaptives",
            "linked_in",
            "alternate_deck",
            "bio",
            "picture",
            "visible_to_commons",
            # password fields are not model fields; they're above
        ]
        widgets = {
            "username": forms.TextInput(),
        }

    def __init__(self, *args, **kwargs):
        self.current_user = kwargs.pop("current_user", None)
        super().__init__(*args, **kwargs)

        if self.instance.pk:
            self.fields["ai_processing_mode"].initial = self.instance.ai_processing_mode
            self.fields["ai_transcript_processing"].initial = self.instance.ai_transcript_processing
            self.fields["ai_pollination"].initial = self.instance.ai_pollination
            self.fields["website_theme"].initial = self.instance.website_theme

        if "user_bioregions" in self.fields:
            visible_bioregions = get_visible_bioregion_queryset(self.current_user)
            if self.instance.pk:
                visible_bioregions = visible_bioregions | Bioregion.objects.filter(
                    pk__in=self.instance.user_bioregions.values_list("pk", flat=True)
                )
            self.fields["user_bioregions"].queryset = visible_bioregions.distinct()

        # If editing, don't allow "invited_by" to be self
        invited_by_queryset = get_visible_user_queryset(self.current_user)
        if self.instance and self.instance.pk:
            invited_by_queryset = invited_by_queryset.exclude(pk=self.instance.pk)
        self.fields["invited_by"].queryset = invited_by_queryset.distinct().order_by("full_name")

        is_admin_editor = bool(
            self.current_user and (
                self.current_user.is_superuser or self.current_user.is_admin()
            )
        )

        if not is_admin_editor:
            self.fields.pop("invited_by", None)
            self.fields.pop("invite_role", None)

        from apps.commons.utils import get_selectable_commons_queryset
        self.fields["visible_to_commons"].queryset = get_selectable_commons_queryset(
            self.current_user, self.instance
        )

    def clean(self):
        cleaned = super().clean()
        pwd = cleaned.get("password") or ""
        cpw = cleaned.get("confirm_password") or ""
        # Only validate if a password was provided
        if pwd or cpw:
            if pwd != cpw:
                raise forms.ValidationError("Passwords don't match.")
            if len(pwd) < 8:
                raise forms.ValidationError("Password must be at least 8 characters long.")

        primary_location = cleaned.get("primary_location")
        selected_locations = cleaned.get("user_locations")
        if primary_location and selected_locations is not None and primary_location not in selected_locations:
            cleaned["user_locations"] = selected_locations | Location.objects.filter(pk=primary_location.pk)

        alternate_deck = cleaned.get("alternate_deck") or ""
        cleaned["alternate_deck"] = slugify(alternate_deck)

        return cleaned

    def save(self, commit=True):
        user = super().save(commit=False)
        pwd = self.cleaned_data.get("password")

        if pwd:
            user.set_password(pwd)

        # Explicitly handle fields rendered outside the ModelForm field list.
        user.view_members = self.cleaned_data.get("view_members", user.view_members)
        user.view_public = self.cleaned_data.get("view_public", user.view_public)
        user.ai_processing_mode = self.cleaned_data.get("ai_processing_mode", user.ai_processing_mode)
        user.ai_transcript_processing = (
            user.ai_processing_mode != User.AI_MODE_NONE
            and self.cleaned_data.get("ai_transcript_processing", False)
        )
        user.ai_pollination = (
            user.ai_processing_mode != User.AI_MODE_NONE
            and self.cleaned_data.get("ai_pollination", False)
        )
        user.website_theme = self.cleaned_data.get("website_theme", user.website_theme)

        if "invite_role" in self.cleaned_data:
            user.invite_role = self.cleaned_data.get("invite_role", user.invite_role)

        if commit:
            user.save()
            self.save_m2m()

        return user


class UserPasswordChangeForm(forms.Form):
    """Separate form for changing user passwords."""

    password = forms.CharField(
        widget=forms.PasswordInput(),
        min_length=8,
        help_text="Password must be at least 8 characters long.",
        required=True,
    )
    confirm_password = forms.CharField(
        widget=forms.PasswordInput(), label="Confirm Password", required=True
    )

    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get("password")
        confirm_password = cleaned_data.get("confirm_password")

        if password and confirm_password and password != confirm_password:
            raise forms.ValidationError("Passwords don't match")

        return cleaned_data

    def save(self, user):
        """Update the user's password."""
        user.set_password(self.cleaned_data["password"])
        user.save()
        return user


class UserPermissionForm(forms.Form):
    groups = forms.ModelMultipleChoiceField(
        queryset=Group.objects.all(),
        widget=forms.CheckboxSelectMultiple,
        label="Access",
        required=False,
    )

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop("user", None)
        super().__init__(*args, **kwargs)
        if self.user and self.user.pk:
            # Set the initial value to all user's groups
            self.fields["groups"].initial = self.user.groups.all()

    def clean(self):
        cleaned_data = super().clean()
        groups = cleaned_data.get("groups", [])

        # If Admin is selected, remove all other groups
        admin_group = Group.objects.filter(name="Admin").first()
        if admin_group in groups:
            cleaned_data["groups"] = [admin_group]

        return cleaned_data
