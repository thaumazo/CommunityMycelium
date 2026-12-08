from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.bioregions.forms import BioregionForm
from apps.bioregions.models import Bioregion
from apps.commons.models import Commons
from apps.stories.forms import StoryForm
from apps.stories.models import Story
from apps.users.forms import UserForm


class CommonsVisibilityEditTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.user = User.objects.create_user(
            username="visibility-editor", full_name="Visibility Editor",
            email="editor@example.com", password="test-password",
        )
        cls.admin = User.objects.create_superuser(username="visibility-admin", password="test-password")
        cls.member_commons = Commons.objects.create(title="My Commons")
        cls.member_commons.members.add(cls.user)
        cls.member_commons.admins.add(cls.user)
        cls.previous_commons = Commons.objects.create(title="Previously shared")
        cls.unrelated_commons = Commons.objects.create(title="Unrelated")
        cls.story = Story.objects.create(title="My Story", created_by=cls.user)
        cls.region = Bioregion.objects.create(title="My Bioregion", created_by=cls.user)
        for instance in (cls.story, cls.region, cls.user):
            instance.visible_to_commons.add(cls.previous_commons)

    def test_regular_user_can_edit_and_retain_commons(self):
        cases = (
            ("story_edit", self.story, {"title": "My Story", "time_precision": "none"}),
            ("bioregion_edit", self.region, {"title": "My Bioregion"}),
            ("user_edit", self.user, {
                "username": self.user.username,
                "full_name": self.user.full_name,
                "email": self.user.email,
            }),
        )
        self.client.force_login(self.user)
        expected = {self.member_commons.pk, self.previous_commons.pk}
        for route, instance, data in cases:
            with self.subTest(route=route):
                url = reverse(route, args=[instance.pk])
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                choices = list(response.context["form"].fields["visible_to_commons"].queryset)
                self.assertEqual({commons.pk for commons in choices}, expected)
                self.assertEqual(len(choices), len(expected))
                invalid = self.client.post(url, {
                    **data, "visible_to_commons": [self.unrelated_commons.pk],
                })
                self.assertEqual(invalid.status_code, 200)
                self.assertIn("visible_to_commons", invalid.context["form"].errors)
                self.assertEqual(
                    set(instance.visible_to_commons.values_list("pk", flat=True)),
                    {self.previous_commons.pk},
                )
                response = self.client.post(url, {
                    **data, "visible_to_commons": list(expected),
                })
                self.assertEqual(response.status_code, 302)
                self.assertEqual(
                    set(instance.visible_to_commons.values_list("pk", flat=True)), expected
                )

    def test_superuser_and_new_forms_keep_expected_choices(self):
        forms = (
            (StoryForm, self.story),
            (BioregionForm, self.region),
            (UserForm, self.user),
        )
        all_ids = {self.member_commons.pk, self.previous_commons.pk, self.unrelated_commons.pk}
        for form_class, instance in forms:
            with self.subTest(form=form_class.__name__):
                form = form_class(instance=instance, current_user=self.admin)
                self.assertEqual(
                    set(form.fields["visible_to_commons"].queryset.values_list("pk", flat=True)),
                    all_ids,
                )
                form = form_class(current_user=self.user)
                self.assertEqual(
                    set(form.fields["visible_to_commons"].queryset.values_list("pk", flat=True)),
                    {self.member_commons.pk},
                )
