from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import Client, SimpleTestCase, TestCase
from django.urls import reverse

from apps.acl.models import ObjectPermission
from apps.bookmarks.models import Bookmark
from apps.capitals.models import Capital
from apps.core.capabilities import (
    Capability,
    CapabilityError,
    CapabilityIntegration,
    check_installed_apps,
    resolve_capabilities,
)
from apps.core.models import CapabilityState
from apps.locations.models import Location
from apps.projects.models import Project, ProjectCapitalIn, ProjectCapitalOut
from apps.stories.models import Story, StoryAttachment


class CapabilityDependencyTests(SimpleTestCase):
    def test_resolves_required_dependencies_once_and_not_integrations(self):
        catalog = (
            Capability("base", ("apps.base",)),
            Capability("one", ("apps.one",), requires=("base",)),
            Capability(
                "two", ("apps.two",), requires=("base",),
                integrates_with=(CapabilityIntegration("optional", "Optional link", "Coupled"),),
            ),
        )
        resolved = resolve_capabilities(catalog, ("two", "one"))
        self.assertEqual([capability.id for capability in resolved], ["base", "two", "one"])

    def test_unknown_capabilities_and_cycles_are_rejected(self):
        cases = (
            ((Capability("one", (), requires=("missing",)),), ("one",), "missing"),
            ((Capability("one", ()),), ("missing",), "missing"),
            (
                (Capability("one", (), requires=("two",)), Capability("two", (), requires=("one",))),
                ("one",),
                "cycle",
            ),
        )
        for catalog, requested, error in cases:
            with self.subTest(error=error), self.assertRaisesRegex(CapabilityError, error):
                resolve_capabilities(catalog, requested)

    def test_duplicate_identity_and_app_ownership_are_rejected(self):
        cases = (
            (Capability("one", ()), Capability("one", ())),
            (Capability("one", ("apps.shared",)), Capability("two", ("apps.shared",))),
        )
        for catalog in cases:
            with self.subTest(catalog=catalog), self.assertRaises(CapabilityError):
                resolve_capabilities(catalog, ("one",))

    def test_missing_owned_and_platform_apps_are_reported(self):
        capability = Capability("one", ("apps.one",), platform_apps=("apps.platform",))
        for missing in ("apps.one", "apps.platform"):
            with self.subTest(missing=missing), self.assertRaisesRegex(CapabilityError, missing):
                check_installed_apps([capability], lambda app: app != missing)

    def test_capitals_command_checks_real_catalog_and_reports_missing_apps(self):
        output = StringIO()
        call_command("check_capabilities", "capitals", stdout=output)
        self.assertIn("capitals", output.getvalue())

        with patch(
            "apps.core.management.commands.check_capabilities.apps.is_installed",
            side_effect=lambda app: app != "apps.acl",
        ):
            with self.assertRaisesRegex(CommandError, "apps.acl"):
                call_command("check_capabilities", "capitals")

        with self.assertRaisesRegex(CommandError, "unknown"):
            call_command("check_capabilities", "unknown")


class CapabilityCatalogViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.staff = User.objects.create_user(username="catalog-staff", is_staff=True)
        cls.member = User.objects.create_user(username="catalog-member")
        cls.admin = User.objects.create_superuser(username="catalog-admin", password="test-password")

    def test_staff_can_view_capitals_and_current_relationships(self):
        url = reverse("core:capability_list")
        self.assertEqual(self.client.get(url).status_code, 302)
        self.client.force_login(self.member)
        self.assertEqual(self.client.get(url).status_code, 302)
        self.assertNotContains(self.client.get(reverse("core:home")), url)
        self.client.force_login(self.staff)
        self.assertContains(self.client.get(reverse("core:home")), url)
        response = self.client.get(url)
        self.assertContains(response, "Partial catalog")
        self.assertContains(response, "Capitals")
        self.assertContains(response, "apps.capitals: installed")
        self.assertContains(response, "Locations")
        self.assertContains(response, "Coordination")
        self.assertContains(response, "Stories")
        self.assertContains(response, "not yet catalogued", count=3)
        self.assertContains(response, "Currently coupled", count=3)
        self.assertEqual(self.client.post(url).status_code, 405)

    def test_reverse_relationships_and_missing_apps_are_reported(self):
        catalog = (
            Capability("base", ("apps.missing",)),
            Capability(
                "dependent", ("apps.capitals",), requires=("base",),
                integrates_with=(CapabilityIntegration("base", "Shared feature", "Connected"),),
            ),
        )
        self.client.force_login(self.staff)
        with patch("apps.core.views.capabilities.CAPABILITIES", catalog):
            response = self.client.get(reverse("core:capability_list"))
        base = response.context["capabilities"][0]
        self.assertEqual(base["required_by"], ["dependent"])
        self.assertEqual(base["integrated_by"][0]["source"], "dependent")
        self.assertContains(response, "apps.missing: not installed")
        self.assertContains(response, "Shared feature")

    def test_only_superusers_can_change_capitals_activation(self):
        url = reverse("core:capability_activation", args=["capitals"])
        self.assertEqual(self.client.post(url, {"action": "deactivate"}).status_code, 302)
        self.client.force_login(self.member)
        self.assertEqual(self.client.post(url, {"action": "deactivate"}).status_code, 302)
        self.client.force_login(self.staff)
        self.assertNotContains(self.client.get(reverse("core:capability_list")), 'value="deactivate"')
        self.assertEqual(self.client.post(url, {"action": "deactivate"}).status_code, 403)
        self.assertFalse(CapabilityState.objects.exists())
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(url).status_code, 405)
        self.assertEqual(self.client.post(url, {"action": "invalid"}).status_code, 400)
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.admin)
        self.assertEqual(csrf_client.post(url, {"action": "deactivate"}).status_code, 403)
        self.assertEqual(
            self.client.post(reverse("core:capability_activation", args=["unknown"]), {"action": "activate"}).status_code,
            404,
        )
        self.assertFalse(CapabilityState.objects.exists())

    def test_activation_checks_missing_apps_and_catalogued_dependents(self):
        url = reverse("core:capability_activation", args=["capitals"])
        self.client.force_login(self.admin)
        with patch("apps.core.views.capabilities.apps.is_installed", return_value=False):
            response = self.client.post(url, {"action": "activate"}, follow=True)
        self.assertContains(response, "requires installed Django app")
        self.assertFalse(CapabilityState.objects.exists())
        catalog = (
            Capability("capitals", ("apps.capitals",)),
            Capability("dependent", (), requires=("capitals",)),
        )
        with patch("apps.core.views.capabilities.CAPABILITIES", catalog):
            response = self.client.post(url, {"action": "deactivate"}, follow=True)
        self.assertContains(response, "requires Capitals")
        self.assertFalse(CapabilityState.objects.exists())

    def test_capitals_lifecycle_preserves_integrations_during_edits(self):
        capital = Capital.objects.create(title="Natural capital")
        other_capital = Capital.objects.create(title="Other capital")
        location = Location.objects.create(title="Garden", created_by=self.admin)
        location_link = location.location_capital_relationships.create(capital=capital)
        project = Project.objects.create(title="Community Move", created_by=self.admin)
        link_in = ProjectCapitalIn.objects.create(project=project, capital=capital)
        link_out = ProjectCapitalOut.objects.create(project=project, capital=capital)
        story = Story.objects.create(title="Linked story", created_by=self.admin)
        capital_type = ContentType.objects.get_for_model(capital)
        bookmark = Bookmark.objects.create(user=self.admin, content_type=capital_type, object_id=capital.pk)
        project_type = ContentType.objects.get_for_model(project)
        relation_type = ContentType.objects.get_for_model(link_in)
        capital_attachment = StoryAttachment.objects.create(
            story=story, content_type=capital_type, object_id=capital.pk, attachment_context="capital context"
        )
        relation_attachment = StoryAttachment.objects.create(
            story=story, content_type=relation_type, object_id=link_in.pk
        )
        project_attachment = StoryAttachment.objects.create(
            story=story, content_type=project_type, object_id=project.pk
        )
        permission = ObjectPermission.objects.create(
            user=self.member, action="view", content_type=relation_type, object_id=link_in.pk
        )
        url = reverse("core:capability_activation", args=["capitals"])
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse("capital_list")), capital.title)
        self.assertEqual(self.client.post(url, {"action": "deactivate"}).status_code, 302)
        self.assertContains(self.client.get(reverse("core:capability_list")), "Inactive")
        self.assertEqual(self.client.get(reverse("capital_list")).status_code, 404)
        self.assertEqual(self.client.get(reverse("capital_detail", args=[capital.pk])).status_code, 404)
        self.assertNotContains(self.client.get(reverse("core:home")), "View Capitals")
        self.assertNotContains(self.client.get(reverse("location_detail", args=[location.pk])), capital.title)
        self.assertNotContains(self.client.get(reverse("move_detail", args=[project.pk])), capital.title)
        self.assertNotContains(self.client.get(reverse("story_detail", args=[story.pk])), capital.title)
        self.assertNotContains(self.client.get(reverse("bookmark_list")), capital.title)
        self.assertEqual(self.client.post(reverse("bookmark_toggle", args=["capitals", "capital", capital.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("story_attachment_options"), {"type": "capital"}).json()["results"], [])
        self.assertEqual(
            self.client.get(reverse("story_create"), {"attach_to_type": "projects.projectcapitalin", "attach_to_id": link_in.pk}).status_code,
            404,
        )
        self.assertEqual(self.client.post(reverse("move_story_import", args=[project.pk])).status_code, 404)

        location_url = reverse("location_edit", args=[location.pk])
        location_form = self.client.get(location_url)
        self.assertNotIn("capitals", location_form.context["form"].fields)
        self.assertEqual(self.client.post(location_url, {
            "title": "Garden edited", "created_by": self.admin.pk, "capitals": [other_capital.pk]
        }).status_code, 302)
        move_url = reverse("move_edit", args=[project.pk])
        move_form = self.client.get(move_url)
        self.assertNotIn("capitals_in", move_form.context["form"].fields)
        self.assertNotIn("capitals_out", move_form.context["form"].fields)
        self.assertEqual(self.client.post(move_url, {
            "title": "Move edited", "created_by": self.admin.pk,
            "phase": "unknown", "state": "unknown", "time_precision": "none",
            "capitals_in": [other_capital.pk], "capitals_out": [other_capital.pk],
        }).status_code, 302)
        story_url = reverse("story_edit", args=[story.pk])
        story_form = self.client.get(story_url)
        self.assertNotContains(story_form, f"capitals.capital:{capital.pk}")
        rejected = self.client.post(story_url, {
            "title": story.title, "created_by": self.admin.pk, "time_precision": "none",
            "attachment_targets": f"capitals.capital:{capital.pk}",
        })
        self.assertEqual(rejected.status_code, 200)
        project_attachment.refresh_from_db()
        self.assertEqual(self.client.post(story_url, {
            "title": story.title, "created_by": self.admin.pk, "time_precision": "none",
            "attachment_targets": f"projects.project:{project.pk}",
        }).status_code, 302)
        for obj in (capital, bookmark, location_link, link_in, link_out, capital_attachment, relation_attachment, permission):
            obj.refresh_from_db()
        self.assertFalse(location.location_capital_relationships.filter(capital=other_capital).exists())
        self.assertFalse(ProjectCapitalIn.objects.filter(project=project, capital=other_capital).exists())
        self.assertFalse(ProjectCapitalOut.objects.filter(project=project, capital=other_capital).exists())
        self.assertTrue(StoryAttachment.objects.filter(story=story, content_type=project_type, object_id=project.pk).exists())

        self.assertEqual(self.client.post(url, {"action": "activate"}).status_code, 302)
        self.assertContains(self.client.get(reverse("capital_list")), capital.title)
        self.assertContains(self.client.get(reverse("location_detail", args=[location.pk])), capital.title)
        self.assertContains(self.client.get(reverse("move_detail", args=[project.pk])), capital.title)
        self.assertContains(self.client.get(reverse("story_detail", args=[story.pk])), capital.title)
        self.assertContains(self.client.get(reverse("bookmark_list")), capital.title)
        self.assertEqual(self.client.get(location_url).context["form"].fields["capitals"].initial, [capital.pk])
