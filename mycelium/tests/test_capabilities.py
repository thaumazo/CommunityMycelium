from io import StringIO
import json
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType
from django.core.management import call_command
from django.core.management.base import CommandError
from django.http import QueryDict
from django.test import Client, SimpleTestCase, TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from apps.acl.models import ObjectPermission
from apps.api.serializers import ChallengeSerializer, CommunitySerializer, ProjectSerializer, UserSerializer
from apps.bookmarks.models import Bookmark
from apps.bioregions.models import Bioregion
from apps.capitals.models import Capital
from apps.challenges.forms import ChallengeForm
from apps.challenges.models import Challenge
from apps.commons.forms import CommonsForm
from apps.commons.models import Commons
from apps.communities.forms import CommunityForm
from apps.communities.models import Community
from apps.core.capabilities import (
    Capability,
    CapabilityError,
    CapabilityIntegration,
    check_installed_apps,
    resolve_capabilities,
)
from apps.core.models import CapabilityState
from apps.locations.models import Location
from apps.locations.forms import LocationForm
from apps.maladaptives.models import Maladaptive, UserMaladaptive
from apps.metacrisis_facets.models import Metacrisis_facet, UserMetacrisisFacet
from apps.projects.forms import ProjectForm
from apps.projects.models import MoveStep, Project, ProjectCapitalIn, ProjectCapitalOut
from apps.relationships.models import Relationship, RelationshipInstance, RelationshipProposal, RelationshipProposalResponse
from apps.resolutions.models import Resolution
from apps.socialroles.models import Socialrole, UserSocialrole
from apps.stories.models import Story, StoryAttachment, StoryLink, StoryMedia
from apps.stories.forms import StoryForm
from apps.users.forms import UserForm
from apps.users.models import BioregionRequest, UserInvite


class MovesActivationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.admin = User.objects.create_superuser(
            username="move-admin", email="move@example.com", password="test-password", full_name="Move Admin"
        )
        cls.staff = User.objects.create_user(username="move-staff", is_staff=True)
        cls.recipient = User.objects.create_user(username="move-recipient", full_name="Recipient")
        cls.region = Bioregion.objects.create(
            title="Move Region", created_by=cls.admin, latitude=49, longitude=-123, radius_km=5,
            view_public=True,
        )
        cls.location = Location.objects.create(
            title="Move Place", created_by=cls.admin, latitude=49, longitude=-123, view_public=True,
        )
        cls.location.bioregions.add(cls.region)
        cls.move = Project.objects.create(
            title="Preserved Move", created_by=cls.admin, primary_location=cls.location, view_public=True,
        )
        cls.move.bioregions.add(cls.region)
        cls.move.owners.add(cls.admin)
        cls.move.members.add(cls.admin)
        cls.step = MoveStep.objects.create(project=cls.move, title="Preserved step", order=1, reviewed_by=cls.admin)
        cls.step.completed_by.add(cls.admin)
        cls.capital = Capital.objects.create(title="Preserved Capital")
        cls.capital_in = ProjectCapitalIn.objects.create(project=cls.move, capital=cls.capital)
        cls.capital_out = ProjectCapitalOut.objects.create(project=cls.move, capital=cls.capital)
        cls.story = Story.objects.create(title="Move Story", created_by=cls.admin)
        cls.attachments = [
            StoryAttachment.objects.create(
                story=cls.story, content_type=ContentType.objects.get_for_model(obj),
                object_id=obj.pk, attachment_context="preserved context",
            ) for obj in (cls.move, cls.capital_in, cls.capital_out)
        ]
        cls.bookmark = Bookmark.objects.create(
            user=cls.admin, content_type=ContentType.objects.get_for_model(cls.move), object_id=cls.move.pk
        )
        cls.permission = ObjectPermission.objects.create(
            user=cls.staff, content_type=ContentType.objects.get_for_model(cls.move),
            object_id=cls.move.pk, action="view",
        )

    def set_active(self, capability, active):
        CapabilityState.objects.update_or_create(capability_id=capability, defaults={"active": active})

    def test_staff_catalog_and_superuser_activation(self):
        self.client.force_login(self.staff)
        entry = next(item for item in self.client.get(reverse("core:capability_list")).context["capabilities"]
                     if item["capability"].id == "moves")
        self.assertTrue(entry["managed"])
        self.assertTrue(entry["active"])
        url = reverse("core:capability_activation", args=["moves"])
        self.assertEqual(self.client.post(url, {"action": "deactivate"}).status_code, 403)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.post(url, {"action": "deactivate"}).status_code, 302)
        self.assertFalse(CapabilityState.objects.get(capability_id="moves").active)
        self.assertEqual(self.client.post(url, {"action": "activate"}).status_code, 302)
        self.assertTrue(CapabilityState.objects.get(capability_id="moves").active)

    def test_pages_api_and_cross_capability_surfaces_are_hidden_and_restored(self):
        self.client.force_login(self.admin)
        self.set_active("moves", False)
        for route, args in (
            ("move_list", []), ("move_create", []), ("move_detail", [self.move.pk]),
            ("move_edit", [self.move.pk]), ("move_delete", [self.move.pk]),
            ("project_list", []), ("project_create", []), ("project_detail", [self.move.pk]),
            ("project_edit", [self.move.pk]), ("project_delete", [self.move.pk]),
            ("project_parent_search", []), ("move_story_import", [self.move.pk]),
            ("move_story_visibility_update", [self.move.pk, self.story.pk]),
            ("move_story_visibility_bulk_update", [self.move.pk]),
            ("move_community_note_decision", [self.move.pk, self.story.pk]),
            ("move_step_create", [self.move.pk]),
            ("move_step_toggle", [self.move.pk, self.step.pk]),
            ("move_step_review", [self.move.pk, self.step.pk]),
        ):
            with self.subTest(route=route):
                self.assertEqual(self.client.get(reverse(route, args=args)).status_code, 404)
                self.assertEqual(self.client.post(reverse(route, args=args)).status_code, 404)
        api = APIClient()
        api.force_authenticate(self.admin)
        for prefix in ("move", "project"):
            self.assertEqual(api.get(reverse(f"{prefix}-list")).status_code, 404)
            self.assertEqual(api.post(reverse(f"{prefix}-list"), {"title": "Rejected"}, format="json").status_code, 404)
            self.assertEqual(api.get(reverse(f"{prefix}-detail", args=[self.move.pk])).status_code, 404)
            self.assertEqual(api.patch(reverse(f"{prefix}-detail", args=[self.move.pk]), {"title": "Rejected"}, format="json").status_code, 404)
            self.assertEqual(api.delete(reverse(f"{prefix}-detail", args=[self.move.pk])).status_code, 404)
        self.assertEqual(api.get(reverse("task-list")).status_code, 200)
        self.assertEqual(self.client.get(reverse("meeting_list")).status_code, 200)
        for route, args in (("core:home", []), ("user_detail", [self.admin.pk]),
                            ("bioregion_detail", [self.region.pk]), ("bioregion_list", [])):
            page = self.client.get(reverse(route, args=args))
            self.assertNotContains(page, self.move.title)
            self.assertNotContains(page, reverse("move_list"))
        user_page = self.client.get(reverse("user_detail", args=[self.admin.pk]), {"tab": "projects"})
        self.assertNotContains(user_page, 'data-tab="projects"')
        self.assertNotEqual(user_page.context["active_tab"], "projects")
        region_page = self.client.get(reverse("bioregion_detail", args=[self.region.pk]), {"tab": "projects"})
        self.assertNotContains(region_page, 'data-tab="projects"')
        self.assertNotContains(region_page, 'id="map-filter-projects"')
        self.assertEqual(region_page.context["map_projects_json"], [])
        self.assertTrue(region_page.context["map_locations_json"])
        self.assertNotEqual(region_page.context["active_tab"], "projects")
        self.assertNotContains(self.client.get(reverse("bookmark_list")), self.move.title)
        self.assertEqual(self.client.post(reverse("bookmark_toggle", args=["projects", "project", self.move.pk])).status_code, 404)
        for obj in (self.move, self.step, self.capital_in, self.capital_out, self.bookmark, self.permission, *self.attachments):
            self.assertTrue(type(obj).objects.filter(pk=obj.pk).exists())
        self.assertTrue(self.step.completed_by.filter(pk=self.admin.pk).exists())
        self.assertEqual(MoveStep.objects.get(pk=self.step.pk).reviewed_by_id, self.admin.pk)
        self.assertTrue(self.move.bioregions.filter(pk=self.region.pk).exists())
        self.set_active("moves", True)
        self.assertContains(self.client.get(reverse("user_detail", args=[self.admin.pk])), self.move.title)
        self.assertContains(self.client.get(reverse("bookmark_list")), self.move.title)
        self.assertTrue(self.client.get(reverse("bioregion_detail", args=[self.region.pk])).context["map_projects_json"])
        self.assertEqual(self.client.get(reverse("move_detail", args=[self.move.pk])).status_code, 200)

    def test_story_connections_and_move_capitals_survive_unrelated_edits(self):
        self.client.force_login(self.admin)
        self.set_active("moves", False)
        self.assertNotContains(self.client.get(reverse("story_detail", args=[self.story.pk])), self.move.title)
        self.assertNotContains(self.client.get(reverse("story_edit", args=[self.story.pk])), 'value="project"')
        self.assertEqual(self.client.get(reverse("story_attachment_options"), {"type": "project"}).json()["results"], [])
        for obj in (self.move, self.capital_in, self.capital_out):
            model = obj._meta.model_name
            self.assertEqual(self.client.get(reverse("story_create"), {
                "attach_to_type": f"projects.{model}", "attach_to_id": obj.pk,
            }).status_code, 404)
            self.assertEqual(self.client.get(reverse("story_list"), {
                "attached_to": f"projects.{model}:{obj.pk}",
            }).status_code, 404)
            response = self.client.post(reverse("story_edit", args=[self.story.pk]), {
                "title": "Rejected", "created_by": self.admin.pk, "time_precision": "none",
                "attachment_targets": f"projects.{model}:{obj.pk}",
            })
            self.assertContains(response, "Capability is inactive")
        self.assertEqual(self.client.post(reverse("story_edit", args=[self.story.pk]), {
            "title": "Unrelated edit", "created_by": self.admin.pk, "time_precision": "none",
            "attachment_targets": "",
        }).status_code, 302)
        for attachment in self.attachments:
            attachment.refresh_from_db()
            self.assertEqual(attachment.attachment_context, "preserved context")
        self.set_active("moves", True)
        self.assertContains(self.client.get(reverse("story_detail", args=[self.story.pk])), self.move.title)

    def test_move_story_capital_bookmark_and_location_switches_are_independent(self):
        self.client.force_login(self.admin)
        for moves in (False, True):
            for capitals in (False, True):
                for stories in (False, True):
                    with self.subTest(moves=moves, capitals=capitals, stories=stories):
                        self.set_active("moves", moves)
                        self.set_active("capitals", capitals)
                        self.set_active("stories", stories)
                        visible_ids = set(self.story.visible_attachments.values_list("pk", flat=True))
                        self.assertEqual(self.attachments[0].pk in visible_ids, moves)
                        self.assertEqual(self.attachments[1].pk in visible_ids, moves and capitals)
                        self.assertEqual(self.attachments[2].pk in visible_ids, moves and capitals)
                        self.assertEqual(
                            self.client.get(reverse("story_detail", args=[self.story.pk])).status_code,
                            200 if stories else 404,
                        )
        for moves in (False, True):
            for locations in (False, True):
                self.set_active("moves", moves)
                self.set_active("locations", locations)
                page = self.client.get(reverse("bioregion_detail", args=[self.region.pk]))
                self.assertEqual(bool(page.context["map_projects_json"]), moves and locations)
                self.assertEqual(bool(page.context["map_locations_json"]), locations)
            for bookmarks in (False, True):
                self.set_active("bookmarks", bookmarks)
                page = self.client.get(reverse("bookmark_list"))
                if bookmarks:
                    self.assertEqual(self.move.title in page.content.decode(), moves)
                else:
                    self.assertEqual(page.status_code, 404)
        self.assertTrue(Bookmark.objects.filter(pk=self.bookmark.pk).exists())
        self.assertEqual(StoryAttachment.objects.filter(pk__in=[a.pk for a in self.attachments]).count(), 3)

    def test_onboarding_completes_without_creating_or_modifying_a_move(self):
        existing = Project.objects.create(title="Existing orientation", orientation_user=self.admin, created_by=self.admin)
        step = MoveStep.objects.create(project=existing, title="Existing progress", order=1)
        step.completed_by.add(self.admin)
        self.admin.onboarding_status = self.admin.ONBOARDING_IN_PROGRESS
        self.admin.onboarding_skipped_sections = ["character", "metacrisis"]
        self.admin.onboarding_step = "activity"
        self.admin.save()
        self.client.force_login(self.admin)
        self.set_active("moves", False)
        self.set_active("stories", False)
        page = self.client.get(reverse("onboarding"))
        self.assertNotContains(page, 'value="explore"')
        self.assertNotContains(page, "Choose your starting Move")
        self.assertEqual(self.client.post(reverse("onboarding"), {"action_finish": "complete"}).status_code, 302)
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.onboarding_status, self.admin.ONBOARDING_COMPLETED)
        self.assertEqual(existing.steps.get().pk, step.pk)
        self.assertTrue(step.completed_by.filter(pk=self.admin.pk).exists())
        self.assertEqual(self.client.get(reverse("onboarding_complete")).status_code, 200)
        user = get_user_model().objects.create_user(
            username="move-orientation", onboarding_status=get_user_model().ONBOARDING_IN_PROGRESS,
            onboarding_skipped_sections=["character", "metacrisis"],
        )
        self.client.force_login(user)
        self.assertEqual(self.client.post(reverse("onboarding"), {"action_finish": "explore"}).status_code, 302)
        user.refresh_from_db()
        self.assertEqual(user.onboarding_status, user.ONBOARDING_COMPLETED)
        self.assertFalse(Project.objects.filter(orientation_user=user).exists())
        self.set_active("moves", True)
        self.assertFalse(Project.objects.filter(orientation_user=user).exists())
        page = self.client.get(reverse("onboarding_complete"))
        self.assertContains(page, "You're ready to explore")
        self.assertNotContains(page, "Open your Orientation Move")

    def test_move_proposals_are_read_only_and_non_move_proposals_continue(self):
        relationship = Relationship.objects.create(title="Collaboration", created_by=self.admin)
        resolution = Resolution.objects.create(title="Agreement", created_by=self.admin)
        proposal = RelationshipProposal.objects.create(
            initiator=self.admin, from_project=self.move, to_person=self.recipient,
            relationship_type=relationship, resolution=resolution,
        )
        other = RelationshipProposal.objects.create(
            initiator=self.admin, from_person=self.admin, to_person=self.recipient,
            relationship_type=relationship, resolution=resolution,
        )
        incoming = RelationshipProposal.objects.create(
            initiator=self.recipient, from_person=self.recipient, to_project=self.move,
            relationship_type=relationship, resolution=resolution,
        )
        self.client.force_login(self.recipient)
        self.set_active("moves", False)
        self.assertContains(self.client.get(reverse("core:home")), "Paused while Moves is inactive")
        page = self.client.get(reverse("relationship_proposal_detail", args=[proposal.pk]))
        self.assertContains(page, self.move.title)
        self.assertContains(page, "Moves is inactive")
        self.assertFalse(page.context["can_respond"])
        for action in ("accepted", "declined", "countered"):
            self.assertEqual(self.client.post(reverse("relationship_proposal_detail", args=[proposal.pk]), {
                "response_action": action, "resolution": resolution.pk,
            }).status_code, 403)
        proposal.refresh_from_db()
        self.assertEqual(proposal.status, RelationshipProposal.Status.PENDING)
        self.assertFalse(RelationshipProposalResponse.objects.filter(proposal=proposal).exists())
        self.assertFalse(RelationshipInstance.objects.filter(from_project=self.move).exists())
        self.assertEqual(self.client.post(reverse("relationship_proposal_detail", args=[other.pk]), {
            "response_action": "accepted",
        }).status_code, 302)
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse("core:home")), "Paused while Moves is inactive")
        self.assertEqual(self.client.post(reverse("relationship_proposal_detail", args=[incoming.pk]), {
            "response_action": "accepted",
        }).status_code, 403)
        incoming.refresh_from_db()
        self.assertEqual(incoming.status, RelationshipProposal.Status.PENDING)
        page = self.client.get(reverse("relationship_proposal_create"))
        self.assertNotIn("from_project", page.context["form"].fields)
        self.assertNotIn("to_project", page.context["form"].fields)
        response = self.client.post(reverse("relationship_proposal_create"), {
            "from_person": self.admin.pk, "to_person": self.recipient.pk,
            "to_project": self.move.pk, "relationship_type": relationship.pk, "resolution": resolution.pk,
        })
        self.assertContains(response, "Moves is inactive")
        self.assertEqual(RelationshipProposal.objects.count(), 3)
        response = self.client.post(reverse("relationship_proposal_create"), {
            "from_person": self.admin.pk, "to_person": self.recipient.pk,
            "relationship_type": relationship.pk, "resolution": resolution.pk,
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(RelationshipProposal.objects.count(), 4)
        self.set_active("moves", True)
        self.client.force_login(self.recipient)
        self.assertTrue(self.client.get(reverse("relationship_proposal_detail", args=[proposal.pk])).context["can_respond"])
        self.assertEqual(self.client.post(reverse("relationship_proposal_detail", args=[proposal.pk]), {
            "response_action": "accepted",
        }).status_code, 302)
        self.assertTrue(RelationshipInstance.objects.filter(from_project=self.move, to_person=self.recipient).exists())


class BookmarksActivationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.admin = User.objects.create_superuser(
            username="bookmark-admin", email="bookmarks@example.com", password="test-password", full_name="M Admin"
        )
        cls.staff = User.objects.create_user(username="bookmark-staff", is_staff=True)
        cls.person_a = User.objects.create_user(username="person-a", full_name="A Person")
        cls.person_z = User.objects.create_user(username="person-z", full_name="Z Person")
        cls.community_a = Community.objects.create(title="A Community", created_by=cls.admin)
        cls.community_z = Community.objects.create(title="Z Community", created_by=cls.admin)
        cls.move_a = Project.objects.create(title="A Move", created_by=cls.admin)
        cls.move_z = Project.objects.create(title="Z Move", created_by=cls.admin)
        cls.story = Story.objects.create(title="Bookmarked Story", created_by=cls.admin)
        cls.bookmarks = []
        for obj in (cls.person_z, cls.community_z, cls.move_z, cls.story):
            cls.bookmarks.append(Bookmark.objects.create(
                user=cls.admin, content_type=ContentType.objects.get_for_model(obj), object_id=obj.pk,
            ))

    def set_active(self, capability, active):
        CapabilityState.objects.update_or_create(capability_id=capability, defaults={"active": active})

    def test_staff_catalog_and_superuser_activation(self):
        self.client.force_login(self.staff)
        entry = next(item for item in self.client.get(reverse("core:capability_list")).context["capabilities"]
                     if item["capability"].id == "bookmarks")
        self.assertTrue(entry["managed"])
        self.assertTrue(entry["active"])
        url = reverse("core:capability_activation", args=["bookmarks"])
        self.assertEqual(self.client.post(url, {"action": "deactivate"}).status_code, 403)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.post(url, {"action": "deactivate"}).status_code, 302)
        self.assertFalse(CapabilityState.objects.get(capability_id="bookmarks").active)
        self.assertEqual(self.client.post(url, {"action": "activate"}).status_code, 302)
        self.assertTrue(CapabilityState.objects.get(capability_id="bookmarks").active)

    def test_routes_controls_sorting_and_bookmarks_are_restored(self):
        self.client.force_login(self.admin)
        targets = (
            ("user_list", "users", self.person_a, self.person_z),
            ("community_list", "communities", self.community_a, self.community_z),
            ("move_list", "projects", self.move_a, self.move_z),
        )
        for route, context_key, first, favourite in targets:
            page = self.client.get(reverse(route))
            items = list(page.context[context_key])
            self.assertLess(items.index(favourite), items.index(first))
            self.assertContains(page, 'aria-label="Remove favourite"')
        detail_url = reverse("community_detail", args=[self.community_z.pk])
        self.assertContains(self.client.get(detail_url), "Favourited")

        self.set_active("bookmarks", False)
        self.assertEqual(self.client.get(reverse("bookmark_list")).status_code, 404)
        toggle_url = reverse("bookmark_toggle", args=["communities", "community", self.community_z.pk])
        self.assertEqual(self.client.get(toggle_url).status_code, 404)
        self.assertEqual(self.client.post(toggle_url).status_code, 404)
        new_toggle_url = reverse("bookmark_toggle", args=["communities", "community", self.community_a.pk])
        self.assertEqual(self.client.post(new_toggle_url).status_code, 404)
        self.assertFalse(Bookmark.objects.filter(
            user=self.admin, content_type=ContentType.objects.get_for_model(self.community_a),
            object_id=self.community_a.pk,
        ).exists())
        for route, context_key, first, favourite in targets:
            page = self.client.get(reverse(route))
            items = list(page.context[context_key])
            self.assertLess(items.index(first), items.index(favourite))
            self.assertNotContains(page, 'aria-label="Remove favourite"')
            self.assertNotContains(page, 'aria-label="Add favourite"')
            self.assertNotContains(page, "bg-amber-50")
        detail = self.client.get(detail_url)
        self.assertNotContains(detail, "Favourited")
        self.assertNotContains(detail, "Favourite</span>")
        self.assertContains(detail, "Details")
        self.assertTrue(all(Bookmark.objects.filter(pk=item.pk).exists() for item in self.bookmarks))

        self.set_active("bookmarks", True)
        self.assertContains(self.client.get(reverse("bookmark_list")), self.story.title)
        for route, context_key, first, favourite in targets:
            page = self.client.get(reverse(route))
            items = list(page.context[context_key])
            self.assertLess(items.index(favourite), items.index(first))
            self.assertContains(page, 'aria-label="Remove favourite"')
        self.assertContains(self.client.get(detail_url), "Favourited")
        self.assertEqual(self.client.post(toggle_url).status_code, 302)
        self.assertFalse(Bookmark.objects.filter(pk=self.bookmarks[1].pk).exists())
        self.assertEqual(self.client.post(toggle_url).status_code, 302)
        self.assertTrue(Bookmark.objects.filter(
            user=self.admin, content_type=ContentType.objects.get_for_model(self.community_z),
            object_id=self.community_z.pk,
        ).exists())

    def test_bookmarks_and_stories_switch_independently(self):
        self.client.force_login(self.admin)
        toggle = reverse("bookmark_toggle", args=["stories", "story", self.story.pk])
        for bookmarks, stories in ((True, True), (False, True), (True, False), (False, False), (True, True)):
            with self.subTest(bookmarks=bookmarks, stories=stories):
                self.set_active("bookmarks", bookmarks)
                self.set_active("stories", stories)
                self.assertEqual(self.client.get(reverse("story_detail", args=[self.story.pk])).status_code, 200 if stories else 404)
                page = self.client.get(reverse("bookmark_list"))
                self.assertEqual(page.status_code, 200 if bookmarks else 404)
                if bookmarks:
                    self.assertEqual(self.story.title in page.content.decode(), stories)
                if not (bookmarks and stories):
                    self.assertEqual(self.client.post(toggle).status_code, 404)
                self.assertTrue(Bookmark.objects.filter(pk=self.bookmarks[-1].pk).exists())

    def test_inactive_explore_creates_browsing_steps_without_rewriting_existing_moves(self):
        from apps.users.views.onboarding import _create_orientation_project

        existing = _create_orientation_project(self.admin, "explore")
        before = list(existing.steps.order_by("order").values_list("pk", "title", "description"))
        self.assertEqual([step[1] for step in before], [
            "Favourite at least one person", "Favourite at least one community", "Favourite at least one Move",
        ])
        user = get_user_model().objects.create_user(
            username="new-orientation", onboarding_status=get_user_model().ONBOARDING_IN_PROGRESS,
            onboarding_skipped_sections=["character", "metacrisis"],
        )
        self.client.force_login(user)
        self.set_active("bookmarks", False)
        self.set_active("stories", False)
        page = self.client.get(reverse("onboarding"))
        self.assertContains(page, "Explore 1 person")
        self.assertNotContains(page, "Favourite 1 person")
        self.assertNotContains(page, 'value="reflect"')
        self.assertEqual(self.client.post(reverse("onboarding"), {"action_finish": "explore"}).status_code, 302)
        user.refresh_from_db()
        self.assertEqual(user.onboarding_status, user.ONBOARDING_COMPLETED)
        move = Project.objects.get(orientation_user=user)
        self.assertEqual(list(move.steps.order_by("order").values_list("title", flat=True)), [
            "Explore a person's profile", "Explore a community", "Explore a Move",
        ])
        self.assertEqual(list(existing.steps.order_by("order").values_list("pk", "title", "description")), before)
        self.set_active("bookmarks", True)
        self.assertEqual(list(move.steps.order_by("order").values_list("title", flat=True)), [
            "Explore a person's profile", "Explore a community", "Explore a Move",
        ])


class StoriesActivationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.admin = User.objects.create_superuser(
            username="stories-admin", email="stories@example.com", password="test-password"
        )
        cls.staff = User.objects.create_user(username="stories-staff", is_staff=True)
        cls.role = Socialrole.objects.create(title="Weaver")
        cls.relation = UserSocialrole.objects.create(user=cls.admin, socialrole=cls.role)
        cls.region = Bioregion.objects.create(title="Story Region", created_by=cls.admin, view_members=True)
        cls.location = Location.objects.create(
            title="Story Location", created_by=cls.admin, latitude=1, longitude=2
        )
        cls.location.bioregions.add(cls.region)
        cls.community = Community.objects.create(title="Story Community", created_by=cls.admin)
        cls.project = Project.objects.create(title="Story Move", created_by=cls.admin)
        cls.capital = Capital.objects.create(title="Story Capital")
        cls.capital_link = ProjectCapitalIn.objects.create(project=cls.project, capital=cls.capital)
        cls.story = Story.objects.create(
            title="A preserved narrative", created_by=cls.admin, primary_location=cls.location,
            view_members=True,
        )
        cls.media = StoryMedia.objects.create(story=cls.story, media_type="video_url", url="https://example.com/video")
        other_story = Story.objects.create(title="Related narrative", created_by=cls.admin)
        cls.story_link = StoryLink.objects.create(from_story=cls.story, to_story=other_story)
        for target in (cls.admin, cls.relation, cls.region, cls.community, cls.project, cls.capital_link):
            StoryAttachment.objects.create(
                story=cls.story, content_type=ContentType.objects.get_for_model(target),
                object_id=target.pk, attachment_context="preserved context",
            )
        cls.bookmark = Bookmark.objects.create(
            user=cls.admin, content_type=ContentType.objects.get_for_model(cls.story), object_id=cls.story.pk
        )
        cls.permission = ObjectPermission.objects.create(
            user=cls.staff, content_type=ContentType.objects.get_for_model(cls.story),
            object_id=cls.story.pk, action="view",
        )

    def set_active(self, capability, active):
        CapabilityState.objects.update_or_create(capability_id=capability, defaults={"active": active})

    def test_staff_catalog_and_superuser_activation(self):
        url = reverse("core:capability_activation", args=["stories"])
        self.client.force_login(self.staff)
        entry = next(item for item in self.client.get(reverse("core:capability_list")).context["capabilities"]
                     if item["capability"].id == "stories")
        self.assertTrue(entry["managed"])
        self.assertTrue(entry["active"])
        self.assertEqual(self.client.post(url, {"action": "deactivate"}).status_code, 403)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.post(url, {"action": "deactivate"}).status_code, 302)
        self.assertFalse(CapabilityState.objects.get(capability_id="stories").active)
        self.assertEqual(self.client.post(url, {"action": "activate"}).status_code, 302)
        self.assertTrue(CapabilityState.objects.get(capability_id="stories").active)

    def test_routes_integrations_and_data_are_restored(self):
        self.client.force_login(self.admin)
        self.set_active("stories", False)
        for route, args in (
            ("story_list", []), ("story_create", []), ("story_attachment_options", []),
            ("story_detail", [self.story.pk]), ("story_edit", [self.story.pk]),
            ("story_delete", [self.story.pk]), ("story_add_media", [self.story.pk]),
            ("story_delete_media", [self.media.pk]),
        ):
            with self.subTest(route=route):
                self.assertEqual(self.client.get(reverse(route, args=args)).status_code, 404)
        for route, args in (
            ("move_story_import", [self.project.pk]),
            ("move_story_visibility_bulk_update", [self.project.pk]),
            ("move_story_visibility_update", [self.project.pk, self.story.pk]),
            ("move_community_note_decision", [self.project.pk, self.story.pk]),
        ):
            with self.subTest(route=route):
                self.assertEqual(self.client.post(reverse(route, args=args)).status_code, 404)

        api = APIClient()
        api.force_authenticate(self.admin)
        self.assertEqual(api.get(reverse("story-list")).status_code, 404)
        self.assertEqual(api.post(reverse("story-list"), {"title": "Blocked"}, format="json").status_code, 404)
        self.assertEqual(api.get(reverse("story-detail", args=[self.story.pk])).status_code, 404)
        self.assertEqual(api.patch(reverse("story-detail", args=[self.story.pk]), {"title": "Blocked"}, format="json").status_code, 404)
        for route, obj in (
            ("user_detail", self.admin), ("user_character", self.admin),
            ("bioregion_detail", self.region), ("community_detail", self.community),
            ("move_detail", self.project),
        ):
            response = self.client.get(reverse(route, args=[obj.pk]), {"tab": "stories"})
            self.assertNotContains(response, self.story.title)
            self.assertNotContains(response, reverse("story_create"))
        move_page = self.client.get(reverse("move_detail", args=[self.project.pk]), {"tab": "community-notes"})
        self.assertContains(move_page, self.capital.title)
        self.assertNotContains(move_page, "Import Stories from JSON")
        self.assertNotContains(move_page, "Community Notes")
        self.assertEqual(move_page.context["active_tab"], "details")
        self.assertContains(self.client.get(reverse("user_character", args=[self.admin.pk])), self.role.title)
        region = self.client.get(reverse("bioregion_detail", args=[self.region.pk]))
        self.assertEqual(region.context["map_stories_json"], [])
        self.assertNotContains(region, 'id="map-filter-stories"')
        self.assertNotContains(self.client.get(reverse("bookmark_list")), self.story.title)
        self.assertEqual(self.client.post(reverse("bookmark_toggle", args=["stories", "story", self.story.pk])).status_code, 404)
        self.assertEqual(StoryAttachment.objects.filter(story=self.story, attachment_context="preserved context").count(), 6)
        self.assertTrue(Bookmark.objects.filter(pk=self.bookmark.pk).exists())
        self.assertTrue(ObjectPermission.objects.filter(pk=self.permission.pk).exists())
        self.assertTrue(StoryMedia.objects.filter(pk=self.media.pk, story=self.story).exists())
        self.assertTrue(StoryLink.objects.filter(pk=self.story_link.pk, from_story=self.story).exists())
        self.story.refresh_from_db()
        self.assertEqual(self.story.primary_location_id, self.location.pk)
        self.set_active("stories", True)
        self.assertContains(self.client.get(reverse("user_character", args=[self.admin.pk])), self.story.title)
        self.assertContains(self.client.get(reverse("bookmark_list")), self.story.title)
        self.assertContains(self.client.get(reverse("move_detail", args=[self.project.pk])), "Import Stories from JSON")
        self.assertEqual(api.get(reverse("story-list")).status_code, 200)
        self.assertEqual(api.get(reverse("story-detail", args=[self.story.pk])).status_code, 200)
        self.assertEqual(api.patch(reverse("story-detail", args=[self.story.pk]), {"title": "API edit"}, format="json").status_code, 200)

    def test_onboarding_does_not_offer_or_create_unavailable_reflect_move(self):
        self.admin.onboarding_status = self.admin.ONBOARDING_IN_PROGRESS
        self.admin.onboarding_step = "activity"
        self.admin.onboarding_skipped_sections = ["character", "metacrisis"]
        self.admin.save()
        self.client.force_login(self.admin)
        self.set_active("stories", False)
        self.assertNotContains(self.client.get(reverse("onboarding")), 'value="reflect"')
        response = self.client.post(reverse("onboarding"), {"action_finish": "reflect"})
        self.assertContains(response, "Stories is inactive")
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.onboarding_status, self.admin.ONBOARDING_IN_PROGRESS)
        self.assertFalse(Project.objects.filter(orientation_user=self.admin).exists())
        self.assertEqual(self.client.post(reverse("onboarding"), {"action_finish": "explore"}).status_code, 302)
        self.assertTrue(Project.objects.filter(orientation_user=self.admin).exists())

    def test_stories_and_facets_switch_independently(self):
        self.admin.user_metacrisis_facets.add(Metacrisis_facet.objects.create(title="Facet"))
        self.client.force_login(self.admin)
        for stories, facets in ((True, True), (False, True), (True, False), (False, False), (True, True)):
            with self.subTest(stories=stories, facets=facets):
                self.set_active("stories", stories)
                self.set_active("metacrisis_facets", facets)
                self.assertEqual(self.client.get(reverse("story_detail", args=[self.story.pk])).status_code, 200 if stories else 404)
                character = self.client.get(reverse("user_character", args=[self.admin.pk]))
                self.assertContains(character, self.role.title)
                self.assertEqual(self.story.title in character.content.decode(), stories)
                self.assertTrue(StoryAttachment.objects.filter(story=self.story, object_id=self.relation.pk,
                    content_type=ContentType.objects.get_for_model(self.relation)).exists())


class PitfallsActivationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.admin = User.objects.create_superuser(
            username="pitfall-admin", email="pitfall@example.com", password="test-password", full_name="Pitfall Admin"
        )
        cls.staff = User.objects.create_user(username="pitfall-staff", is_staff=True)
        cls.pitfall = Maladaptive.objects.create(title="An example Pitfall")
        cls.relation = UserMaladaptive.objects.create(user=cls.admin, maladaptive=cls.pitfall)
        cls.story = Story.objects.create(title="A Pitfall story", created_by=cls.admin)
        cls.attachment = StoryAttachment.objects.create(
            story=cls.story, content_type=ContentType.objects.get_for_model(cls.relation),
            object_id=cls.relation.pk, attachment_context="preserved context",
        )
        cls.bookmark = Bookmark.objects.create(
            user=cls.admin, content_type=ContentType.objects.get_for_model(cls.pitfall), object_id=cls.pitfall.pk
        )
        cls.permission = ObjectPermission.objects.create(
            user=cls.staff, content_type=ContentType.objects.get_for_model(cls.relation),
            object_id=cls.relation.pk, action="view",
        )

    def set_active(self, capability, active):
        CapabilityState.objects.update_or_create(capability_id=capability, defaults={"active": active})

    def test_staff_catalog_and_superuser_activation(self):
        url = reverse("core:capability_activation", args=["pitfalls"])
        self.client.force_login(self.staff)
        entry = next(item for item in self.client.get(reverse("core:capability_list")).context["capabilities"]
                     if item["capability"].id == "pitfalls")
        self.assertTrue(entry["managed"])
        self.assertTrue(entry["active"])
        self.assertEqual(self.client.post(url, {"action": "deactivate"}).status_code, 403)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.post(url, {"action": "deactivate"}).status_code, 302)
        self.assertFalse(CapabilityState.objects.get(capability_id="pitfalls").active)
        self.assertEqual(self.client.post(url, {"action": "activate"}).status_code, 302)
        self.assertTrue(CapabilityState.objects.get(capability_id="pitfalls").active)

    def test_routes_profile_forms_api_and_bookmarks_preserve_relationships(self):
        self.client.force_login(self.admin)
        self.set_active("pitfalls", False)
        for route in ("maladaptive_list", "maladaptive_create"):
            self.assertEqual(self.client.get(reverse(route)).status_code, 404)
        for route in ("maladaptive_detail", "maladaptive_edit", "maladaptive_delete"):
            self.assertEqual(self.client.get(reverse(route, args=[self.pitfall.pk])).status_code, 404)
        for route, args in (
            ("core:home", []), ("user_detail", [self.admin.pk]),
            ("user_edit", [self.admin.pk]), ("user_character", [self.admin.pk]),
        ):
            page = self.client.get(reverse(route, args=args))
            self.assertNotContains(page, self.pitfall.title)
            self.assertNotContains(page, reverse("maladaptive_list"))
        self.assertNotIn("user_maladaptives", self.client.get(reverse("user_edit", args=[self.admin.pk])).context["form"].fields)
        form = UserForm(
            {"username": self.admin.username, "email": self.admin.email, "full_name": "Updated"},
            instance=self.admin, current_user=self.admin,
        )
        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        response = self.client.post(reverse("user_edit", args=[self.admin.pk]), {
            "username": self.admin.username, "email": self.admin.email,
            "full_name": "Must not save", "user_maladaptives": self.pitfall.pk,
        })
        self.assertContains(response, "Pitfalls is inactive")
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.full_name, "Updated")
        api = APIClient()
        api.force_authenticate(self.admin)
        self.assertNotIn("user_maladaptives", api.get(reverse("api_user_me")).data)
        for value in ([], [self.pitfall.pk], None):
            response = api.patch(reverse("user-detail", args=[self.admin.pk]), {"user_maladaptives": value}, format="json")
            self.assertEqual(response.status_code, 400)
            self.assertIn("user_maladaptives", response.data)
        response = api.patch(reverse("user-detail", args=[self.admin.pk]), {"full_name": "API update"}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(self.client.get(reverse("bookmark_list")), self.pitfall.title)
        self.assertEqual(self.client.post(reverse("bookmark_toggle", args=["maladaptives", "maladaptive", self.pitfall.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("bookmark_toggle", args=["maladaptives", "usermaladaptive", self.relation.pk])).status_code, 404)
        self.assertTrue(UserMaladaptive.objects.filter(pk=self.relation.pk).exists())
        self.assertTrue(Bookmark.objects.filter(pk=self.bookmark.pk).exists())
        self.assertTrue(ObjectPermission.objects.filter(pk=self.permission.pk).exists())
        self.set_active("pitfalls", True)
        self.assertContains(self.client.get(reverse("user_detail", args=[self.admin.pk])), self.pitfall.title)
        self.assertContains(self.client.get(reverse("bookmark_list")), self.pitfall.title)
        self.assertIn("user_maladaptives", UserSerializer(self.admin).fields)

    def test_story_attachment_is_hidden_and_preserved_across_edits(self):
        self.client.force_login(self.admin)
        self.set_active("pitfalls", False)
        self.assertNotContains(self.client.get(reverse("story_detail", args=[self.story.pk])), self.pitfall.title)
        self.assertNotContains(self.client.get(reverse("story_edit", args=[self.story.pk])), 'value="user_maladaptive"')
        self.assertEqual(self.client.get(reverse("story_attachment_options"), {"type": "user_maladaptive"}).json()["results"], [])
        self.assertEqual(self.client.get(reverse("story_create"), {
            "attach_to_type": "maladaptives.usermaladaptive", "attach_to_id": self.relation.pk,
        }).status_code, 404)
        self.assertEqual(self.client.get(reverse("story_list"), {
            "attached_to": f"maladaptives.usermaladaptive:{self.relation.pk}",
        }).status_code, 404)
        response = self.client.post(reverse("story_edit", args=[self.story.pk]), {
            "title": "Rejected", "created_by": self.admin.pk, "time_precision": "none",
            "attachment_targets": f"maladaptives.usermaladaptive:{self.relation.pk}",
        })
        self.assertContains(response, "Capability is inactive")
        self.assertEqual(self.client.post(reverse("story_edit", args=[self.story.pk]), {
            "title": "Edited story", "created_by": self.admin.pk, "time_precision": "none", "attachment_targets": "",
        }).status_code, 302)
        self.attachment.refresh_from_db()
        self.assertEqual(self.attachment.attachment_context, "preserved context")
        self.set_active("pitfalls", True)
        self.assertContains(self.client.get(reverse("story_detail", args=[self.story.pk])), self.pitfall.title)
        self.assertContains(self.client.get(reverse("user_character", args=[self.admin.pk])), "Edited story")

    def test_onboarding_skips_pitfalls_and_preserves_progress(self):
        self.admin.onboarding_status = self.admin.ONBOARDING_IN_PROGRESS
        self.admin.onboarding_step = "pitfalls"
        self.admin.onboarding_completed_sections = ["pitfalls"]
        self.admin.onboarding_skipped_sections = ["character", "metacrisis"]
        self.admin.save()
        self.client.force_login(self.admin)
        self.set_active("pitfalls", False)
        page = self.client.get(reverse("onboarding"))
        self.assertEqual(page.context["current_section"], "commons")
        self.assertNotContains(page, 'data-tab="pitfalls"')
        self.assertNotContains(page, 'name="user_maladaptives"')
        self.assertContains(page, "Story about a lesson learned")
        self.assertEqual(self.client.post(reverse("onboarding"), {"action_save": "pitfalls"}).status_code, 302)
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.onboarding_step, "pitfalls")
        response = self.client.post(reverse("onboarding"), {
            "action_save": "commons", "user_maladaptives": self.pitfall.pk,
        })
        self.assertContains(response, "Pitfalls is inactive")
        self.assertTrue(UserMaladaptive.objects.filter(pk=self.relation.pk).exists())
        self.assertEqual(self.client.post(reverse("onboarding"), {"action_save": "commons"}).status_code, 302)
        self.assertTrue(UserMaladaptive.objects.filter(pk=self.relation.pk).exists())
        self.assertEqual(self.client.post(reverse("onboarding"), {"action_finish": "reflect"}).status_code, 302)
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.onboarding_status, self.admin.ONBOARDING_COMPLETED)
        self.assertIn("pitfalls", self.admin.onboarding_completed_sections)
        self.assertTrue(UserMaladaptive.objects.filter(pk=self.relation.pk).exists())
        self.assertEqual(Project.objects.get(orientation_user=self.admin).steps.order_by("order")[2].title,
                         "Write a story about a lesson learned")

    def test_stories_and_pitfalls_switch_independently(self):
        self.client.force_login(self.admin)
        for stories, pitfalls in ((True, True), (False, True), (True, False), (False, False), (True, True)):
            with self.subTest(stories=stories, pitfalls=pitfalls):
                self.set_active("stories", stories)
                self.set_active("pitfalls", pitfalls)
                self.assertEqual(self.client.get(reverse("story_detail", args=[self.story.pk])).status_code, 200 if stories else 404)
                self.assertEqual(self.client.get(reverse("maladaptive_list")).status_code, 200 if pitfalls else 404)
                page = self.client.get(reverse("user_character", args=[self.admin.pk]))
                self.assertEqual(self.pitfall.title in page.content.decode(), pitfalls)
                self.assertEqual(self.story.title in page.content.decode(), stories and pitfalls)
                self.assertTrue(StoryAttachment.objects.filter(pk=self.attachment.pk).exists())

    def test_reflect_with_all_character_capabilities_inactive(self):
        self.admin.onboarding_status = self.admin.ONBOARDING_IN_PROGRESS
        self.admin.onboarding_completed_sections = ["pitfalls", "character", "metacrisis"]
        self.admin.save()
        self.client.force_login(self.admin)
        for capability in ("pitfalls", "social_roles", "metacrisis_facets"):
            self.set_active(capability, False)
        page = self.client.get(reverse("onboarding"))
        self.assertContains(page, "Story about an experience")
        self.assertContains(page, "Story about how you contribute")
        self.assertContains(page, "Story about a lesson learned")
        self.assertEqual(self.client.post(reverse("onboarding"), {"action_finish": "reflect"}).status_code, 302)
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.onboarding_status, self.admin.ONBOARDING_COMPLETED)
        self.assertTrue({"pitfalls", "character", "metacrisis"} <= set(self.admin.onboarding_completed_sections))
        titles = list(Project.objects.get(orientation_user=self.admin).steps.order_by("order").values_list("title", flat=True))
        self.assertEqual(titles, ["Write a story about an experience", "Write a story about how you contribute",
                                  "Write a story about a lesson learned"])

    def test_reflect_steps_follow_all_character_capability_combinations(self):
        from itertools import product
        from apps.users.views.onboarding import _create_orientation_project

        User = get_user_model()
        for facets, roles, pitfalls in product((False, True), repeat=3):
            with self.subTest(facets=facets, roles=roles, pitfalls=pitfalls):
                self.set_active("metacrisis_facets", facets)
                self.set_active("social_roles", roles)
                self.set_active("pitfalls", pitfalls)
                user = User.objects.create_user(username=f"reflect-{facets}-{roles}-{pitfalls}")
                move = _create_orientation_project(user, "reflect")
                titles = list(move.steps.order_by("order").values_list("title", flat=True))
                self.assertEqual(titles, [
                    "Write a story tagged to a Metacrisis facet" if facets else "Write a story about an experience",
                    "Write a story tagged to a Social Role" if roles else "Write a story about how you contribute",
                    "Write a story tagged to a Pitfall" if pitfalls else "Write a story about a lesson learned",
                ])


class SocialRolesActivationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.admin = User.objects.create_superuser(
            username="role-admin", email="role@example.com", password="test-password", full_name="Role Admin"
        )
        cls.staff = User.objects.create_user(username="role-staff", is_staff=True)
        cls.role = Socialrole.objects.create(title="Community Weaver", image_path="weaver.png")
        cls.relation = UserSocialrole.objects.create(user=cls.admin, socialrole=cls.role)
        cls.story = Story.objects.create(title="A role story", created_by=cls.admin)
        cls.attachment = StoryAttachment.objects.create(
            story=cls.story, content_type=ContentType.objects.get_for_model(cls.relation),
            object_id=cls.relation.pk, attachment_context="role context",
        )
        cls.bookmark = Bookmark.objects.create(
            user=cls.admin, content_type=ContentType.objects.get_for_model(cls.role), object_id=cls.role.pk
        )
        cls.permission = ObjectPermission.objects.create(
            user=cls.staff, content_type=ContentType.objects.get_for_model(cls.relation),
            object_id=cls.relation.pk, action="view",
        )

    def set_active(self, capability, active):
        CapabilityState.objects.update_or_create(capability_id=capability, defaults={"active": active})

    def test_staff_catalog_and_superuser_activation(self):
        url = reverse("core:capability_activation", args=["social_roles"])
        self.client.force_login(self.staff)
        entry = next(item for item in self.client.get(reverse("core:capability_list")).context["capabilities"]
                     if item["capability"].id == "social_roles")
        self.assertTrue(entry["managed"])
        self.assertTrue(entry["active"])
        self.assertTrue(any(item["source"] == "stories" for item in entry["integrated_by"]))
        self.assertEqual(self.client.post(url, {"action": "deactivate"}).status_code, 403)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.post(url, {"action": "deactivate"}).status_code, 302)
        self.assertFalse(CapabilityState.objects.get(capability_id="social_roles").active)
        self.assertEqual(self.client.post(url, {"action": "activate"}).status_code, 302)
        self.assertTrue(CapabilityState.objects.get(capability_id="social_roles").active)

    def test_routes_profile_forms_api_and_bookmarks_preserve_relationships(self):
        self.client.force_login(self.admin)
        self.set_active("social_roles", False)
        for route in ("socialrole_list", "socialrole_create"):
            self.assertEqual(self.client.get(reverse(route)).status_code, 404)
        for route in ("socialrole_detail", "socialrole_edit", "socialrole_delete"):
            self.assertEqual(self.client.get(reverse(route, args=[self.role.pk])).status_code, 404)
        for route, args in (
            ("core:home", []), ("user_detail", [self.admin.pk]),
            ("user_edit", [self.admin.pk]), ("user_character", [self.admin.pk]),
        ):
            page = self.client.get(reverse(route, args=args))
            self.assertNotContains(page, self.role.title)
            self.assertNotContains(page, reverse("socialrole_list"))
        edit_page = self.client.get(reverse("user_edit", args=[self.admin.pk]))
        self.assertNotIn("user_socialroles", edit_page.context["form"].fields)
        form = UserForm(
            {"username": self.admin.username, "email": self.admin.email, "full_name": "Updated"},
            instance=self.admin, current_user=self.admin,
        )
        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        self.assertTrue(UserSocialrole.objects.filter(pk=self.relation.pk).exists())
        response = self.client.post(reverse("user_edit", args=[self.admin.pk]), {
            "username": self.admin.username, "email": self.admin.email,
            "full_name": "Must not save", "user_socialroles": self.role.pk,
        })
        self.assertContains(response, "Social Roles is inactive")
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.full_name, "Updated")
        serializer = UserSerializer(self.admin, data={"full_name": "API update"}, partial=True)
        self.assertTrue(serializer.is_valid(), serializer.errors)
        serializer.save()
        self.assertNotIn("user_socialroles", serializer.fields)
        for value in ([], [self.role.pk], None):
            serializer = UserSerializer(self.admin, data={"user_socialroles": value}, partial=True)
            self.assertFalse(serializer.is_valid())
            self.assertIn("user_socialroles", serializer.errors)
        api = APIClient()
        api.force_authenticate(self.admin)
        self.assertNotIn("user_socialroles", api.get(reverse("api_user_me")).data)
        response = api.patch(reverse("user-detail", args=[self.admin.pk]), {"user_socialroles": []}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("user_socialroles", response.data)
        self.assertTrue(UserSocialrole.objects.filter(pk=self.relation.pk).exists())
        self.assertNotContains(self.client.get(reverse("bookmark_list")), self.role.title)
        self.assertEqual(self.client.post(reverse("bookmark_toggle", args=["socialroles", "socialrole", self.role.pk])).status_code, 404)
        self.assertTrue(Bookmark.objects.filter(pk=self.bookmark.pk).exists())
        self.assertTrue(ObjectPermission.objects.filter(pk=self.permission.pk).exists())
        self.set_active("social_roles", True)
        self.assertContains(self.client.get(reverse("user_detail", args=[self.admin.pk])), self.role.title)
        self.assertContains(self.client.get(reverse("bookmark_list")), self.role.title)
        self.assertIn("user_socialroles", UserSerializer(self.admin).fields)

    def test_story_attachment_is_hidden_and_preserved_across_edits(self):
        self.client.force_login(self.admin)
        self.set_active("social_roles", False)
        self.assertNotContains(self.client.get(reverse("story_detail", args=[self.story.pk])), self.role.title)
        self.assertNotContains(self.client.get(reverse("story_edit", args=[self.story.pk])), 'value="user_socialrole"')
        self.assertEqual(self.client.get(reverse("story_attachment_options"), {"type": "user_socialrole"}).json()["results"], [])
        self.assertEqual(self.client.get(reverse("story_create"), {
            "attach_to_type": "socialroles.usersocialrole", "attach_to_id": self.relation.pk,
        }).status_code, 404)
        self.assertEqual(self.client.get(reverse("story_list"), {
            "attached_to": f"socialroles.usersocialrole:{self.relation.pk}",
        }).status_code, 404)
        response = self.client.post(reverse("story_edit", args=[self.story.pk]), {
            "title": "Rejected", "created_by": self.admin.pk, "time_precision": "none",
            "attachment_targets": f"socialroles.usersocialrole:{self.relation.pk}",
        })
        self.assertContains(response, "Capability is inactive")
        self.story.refresh_from_db()
        self.assertEqual(self.story.title, "A role story")
        self.assertEqual(self.client.post(reverse("story_edit", args=[self.story.pk]), {
            "title": "Edited story", "created_by": self.admin.pk, "time_precision": "none", "attachment_targets": "",
        }).status_code, 302)
        self.attachment.refresh_from_db()
        self.assertEqual(self.attachment.attachment_context, "role context")
        self.set_active("social_roles", True)
        self.assertContains(self.client.get(reverse("story_detail", args=[self.story.pk])), self.role.title)
        self.assertContains(self.client.get(reverse("user_character", args=[self.admin.pk])), "Edited story")

    def test_onboarding_skips_role_section_and_preserves_progress(self):
        self.client.force_login(self.admin)
        self.admin.onboarding_status = self.admin.ONBOARDING_IN_PROGRESS
        self.admin.onboarding_step = "character"
        self.admin.onboarding_completed_sections = ["character"]
        self.admin.onboarding_skipped_sections = ["metacrisis"]
        self.admin.save()
        self.set_active("social_roles", False)
        page = self.client.get(reverse("onboarding"))
        self.assertEqual(page.context["current_section"], "metacrisis")
        self.assertNotContains(page, 'data-tab="character"')
        self.assertNotContains(page, 'name="user_socialroles"')
        self.assertContains(page, "Story about how you contribute")
        self.assertEqual(self.client.post(reverse("onboarding"), {"action_save": "character"}).status_code, 302)
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.onboarding_step, "character")
        self.assertEqual(self.client.post(reverse("onboarding"), {"action_finish": "reflect"}).status_code, 302)
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.onboarding_status, self.admin.ONBOARDING_COMPLETED)
        self.assertIn("character", self.admin.onboarding_completed_sections)
        self.assertTrue(UserSocialrole.objects.filter(pk=self.relation.pk).exists())
        move = Project.objects.get(orientation_user=self.admin)
        self.assertEqual(move.steps.order_by("order")[1].title, "Write a story about how you contribute")

    def test_onboarding_with_roles_and_facets_inactive_preserves_both(self):
        facet = Metacrisis_facet.objects.create(title="Orientation facet")
        self.admin.user_metacrisis_facets.add(facet)
        self.admin.onboarding_status = self.admin.ONBOARDING_IN_PROGRESS
        self.admin.onboarding_step = "character"
        self.admin.onboarding_completed_sections = ["character", "metacrisis"]
        self.admin.save()
        self.client.force_login(self.admin)
        self.set_active("social_roles", False)
        self.set_active("metacrisis_facets", False)
        page = self.client.get(reverse("onboarding"))
        self.assertEqual(page.context["current_section"], "pitfalls")
        self.assertContains(page, "Story about an experience")
        self.assertContains(page, "Story about how you contribute")
        self.assertEqual(self.client.post(reverse("onboarding"), {"action_finish": "reflect"}).status_code, 302)
        self.admin.refresh_from_db()
        self.assertIn("character", self.admin.onboarding_completed_sections)
        self.assertIn("metacrisis", self.admin.onboarding_completed_sections)
        self.assertTrue(UserSocialrole.objects.filter(pk=self.relation.pk).exists())
        self.assertTrue(self.admin.user_metacrisis_facets.filter(pk=facet.pk).exists())
        titles = list(Project.objects.get(orientation_user=self.admin).steps.order_by("order").values_list("title", flat=True))
        self.assertEqual(titles[:2], ["Write a story about an experience", "Write a story about how you contribute"])

    def test_stories_and_social_roles_switch_independently(self):
        self.client.force_login(self.admin)
        for stories, roles in ((True, True), (False, True), (True, False), (False, False), (True, True)):
            with self.subTest(stories=stories, roles=roles):
                self.set_active("stories", stories)
                self.set_active("social_roles", roles)
                self.assertEqual(self.client.get(reverse("story_detail", args=[self.story.pk])).status_code, 200 if stories else 404)
                self.assertEqual(self.client.get(reverse("socialrole_list")).status_code, 200 if roles else 404)
                character = self.client.get(reverse("user_character", args=[self.admin.pk])).content.decode()
                self.assertEqual(self.role.title in character, roles)
                self.assertEqual(self.story.title in character, roles and stories)
                self.assertTrue(StoryAttachment.objects.filter(pk=self.attachment.pk).exists())
                self.assertTrue(UserSocialrole.objects.filter(pk=self.relation.pk).exists())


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
        self.assertContains(response, "not yet catalogued")
        self.assertContains(response, "Currently coupled")
        by_id = {entry["capability"].id: entry for entry in response.context["capabilities"]}
        self.assertTrue(by_id["locations"]["managed"])
        self.assertTrue(next(i for i in by_id["capitals"]["integrations"] if i["details"].target == "locations")["catalogued"])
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


class LocationsActivationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.admin = User.objects.create_superuser(
            username="locations-admin", email="admin@example.com", password="test-password", full_name="Admin"
        )
        cls.staff = User.objects.create_user(username="locations-staff", is_staff=True)
        cls.capital = Capital.objects.create(title="Natural capital")
        cls.location = Location.objects.create(
            title="Garden", created_by=cls.admin, latitude="49.2", longitude="-123.1", view_members=True
        )
        cls.location_link = cls.location.location_capital_relationships.create(capital=cls.capital)

    def set_active(self, capability, active):
        response = self.client.post(
            reverse("core:capability_activation", args=[capability]),
            {"action": "activate" if active else "deactivate"},
        )
        self.assertEqual(response.status_code, 302)

    def test_only_superusers_manage_locations(self):
        url = reverse("core:capability_activation", args=["locations"])
        self.client.force_login(self.staff)
        self.assertEqual(self.client.post(url, {"action": "deactivate"}).status_code, 403)
        self.assertFalse(CapabilityState.objects.filter(capability_id="locations").exists())
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(url).status_code, 405)
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.admin)
        self.assertEqual(csrf_client.post(url, {"action": "deactivate"}).status_code, 403)
        self.assertEqual(self.client.post(url, {"action": "invalid"}).status_code, 400)

    def test_capitals_and_locations_activation_combinations(self):
        self.client.force_login(self.admin)
        story = Story.objects.create(title="Combined story", created_by=self.admin)
        attachments = [
            StoryAttachment.objects.create(
                story=story, content_type=ContentType.objects.get_for_model(obj), object_id=obj.pk
            )
            for obj in (self.location, self.capital)
        ]
        for locations_active, capitals_active in ((True, True), (True, False), (False, True), (False, False), (True, True)):
            with self.subTest(locations_active=locations_active, capitals_active=capitals_active):
                self.set_active("locations", locations_active)
                self.set_active("capitals", capitals_active)
                self.assertEqual(self.client.get(reverse("location_list")).status_code, 200 if locations_active else 404)
                self.assertEqual(self.client.get(reverse("capital_list")).status_code, 200 if capitals_active else 404)
                story_detail = self.client.get(reverse("story_detail", args=[story.pk])).content.decode()
                self.assertEqual(self.location.title in story_detail, locations_active)
                self.assertEqual(self.capital.title in story_detail, capitals_active)
                if locations_active:
                    response = self.client.get(reverse("location_edit", args=[self.location.pk]))
                    self.assertEqual("capitals" in response.context["form"].fields, capitals_active)
                    detail = self.client.get(reverse("location_detail", args=[self.location.pk]))
                    self.assertEqual(self.capital.title in detail.content.decode(), capitals_active)
                if not locations_active and not capitals_active:
                    response = self.client.post(reverse("story_edit", args=[story.pk]), {
                        "title": story.title, "created_by": self.admin.pk, "time_precision": "none",
                        "attachment_targets": "",
                    })
                    self.assertEqual(response.status_code, 302)
                    for attachment in attachments:
                        attachment.refresh_from_db()
                self.location_link.refresh_from_db()

    def test_edits_preserve_hidden_location_relationships_and_attachments(self):
        community = Community.objects.create(title="Organization", created_by=self.admin, primary_location=self.location)
        project = Project.objects.create(title="Move", created_by=self.admin, primary_location=self.location)
        story = Story.objects.create(title="Story", created_by=self.admin, primary_location=self.location)
        self.admin.primary_location = self.location
        self.admin.save(update_fields=["primary_location"])
        for obj, field in ((community, "locations"), (project, "locations"), (story, "locations"), (self.admin, "user_locations")):
            getattr(obj, field).add(self.location)
        location_type = ContentType.objects.get_for_model(self.location)
        attachment = StoryAttachment.objects.create(
            story=story, content_type=location_type, object_id=self.location.pk, attachment_context="place context"
        )
        bookmark = Bookmark.objects.create(user=self.admin, content_type=location_type, object_id=self.location.pk)
        permission = ObjectPermission.objects.create(
            user=self.staff, action="view", content_type=location_type, object_id=self.location.pk
        )

        self.client.force_login(self.admin)
        self.set_active("locations", False)
        self.assertEqual(self.client.get(reverse("location_geocode_lookup")).status_code, 404)
        self.assertNotContains(self.client.get(reverse("bookmark_list")), self.location.title)
        self.assertEqual(self.client.post(reverse("bookmark_toggle", args=["locations", "location", self.location.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("story_attachment_options"), {"type": "location"}).json()["results"], [])
        self.assertEqual(self.client.get(reverse("story_create"), {
            "attach_to_type": "locations.location", "attach_to_id": self.location.pk,
        }).status_code, 404)
        self.assertNotContains(self.client.get(reverse("story_detail", args=[story.pk])), self.location.title)
        for route, obj in (("community_detail", community), ("move_detail", project), ("user_detail", self.admin)):
            response = self.client.get(reverse(route, args=[obj.pk]), {"tab": "locations"})
            self.assertNotContains(response, self.location.title)
            self.assertNotEqual(response.context["active_tab"], "locations")
        for route, obj in (("community_edit", community), ("move_edit", project), ("user_edit", self.admin), ("story_edit", story)):
            response = self.client.get(reverse(route, args=[obj.pk]))
            self.assertNotContains(response, 'name="primary_location"')
            self.assertNotContains(response, reverse("location_create"))

        forms = (
            (CommunityForm, community, {"title": "Edited organization"}, "locations"),
            (ProjectForm, project, {"title": "Edited move", "phase": "unknown", "state": "unknown", "time_precision": "none"}, "locations"),
            (StoryForm, story, {"title": "Edited story", "time_precision": "none"}, "locations"),
            (UserForm, self.admin, {"username": self.admin.username, "email": self.admin.email, "full_name": "Edited admin"}, "user_locations"),
        )
        for form_class, obj, data, field in forms:
            with self.subTest(form=form_class.__name__):
                submitted = QueryDict(mutable=True)
                submitted.update({**data, "primary_location": str(self.location.pk)})
                submitted.setlist(field, [str(self.location.pk)])
                form = form_class(submitted, instance=obj, current_user=self.admin)
                self.assertNotIn("primary_location", form.fields)
                self.assertNotIn(field, form.fields)
                self.assertTrue(form.is_valid(), form.errors)
                form.save()
                obj.refresh_from_db()
                self.assertEqual(obj.primary_location_id, self.location.pk)
                self.assertTrue(getattr(obj, field).filter(pk=self.location.pk).exists())
        story_edit = reverse("story_edit", args=[story.pk])
        self.assertNotContains(self.client.get(story_edit), f"locations.location:{self.location.pk}")
        rejected = self.client.post(story_edit, {
            "title": story.title, "created_by": self.admin.pk, "time_precision": "none",
            "attachment_targets": f"locations.location:{self.location.pk}",
        })
        self.assertEqual(rejected.status_code, 200)
        attachment.refresh_from_db()
        self.assertEqual(self.client.post(story_edit, {
            "title": story.title, "created_by": self.admin.pk, "time_precision": "none", "attachment_targets": "",
        }).status_code, 302)
        for obj in (self.location, self.location_link, attachment, bookmark, permission):
            obj.refresh_from_db()
        self.set_active("locations", True)
        self.assertContains(self.client.get(reverse("story_detail", args=[story.pk])), self.location.title)
        self.assertContains(self.client.get(reverse("bookmark_list")), self.location.title)

    def test_bioregion_map_hides_location_derived_markers(self):
        region = Bioregion.objects.create(
            title="Region", created_by=self.admin, latitude="49.2", longitude="-123.1", radius_km=5, view_members=True
        )
        self.location.bioregions.add(region)
        project = Project.objects.create(title="Move", created_by=self.admin, primary_location=self.location, view_members=True)
        community = Community.objects.create(title="Organization", created_by=self.admin, primary_location=self.location, view_members=True)
        story = Story.objects.create(title="Story", created_by=self.admin, primary_location=self.location, view_members=True)
        project.bioregions.add(region)
        community.bioregions.add(region)
        self.admin.primary_location = self.location
        self.admin.save(update_fields=["primary_location"])
        self.admin.user_bioregions.add(region)
        self.client.force_login(self.admin)
        url = reverse("bioregion_detail", args=[region.pk])
        active = self.client.get(url)
        for key in ("map_locations_json", "map_projects_json", "map_communities_json", "map_people_json", "map_stories_json"):
            self.assertTrue(active.context[key], key)
        self.set_active("locations", False)
        inactive = self.client.get(url)
        self.assertContains(inactive, "Bioregion Map")
        for key in ("map_locations_json", "map_projects_json", "map_communities_json", "map_people_json", "map_stories_json"):
            self.assertEqual(inactive.context[key], [], key)


class BioregionsActivationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.admin = User.objects.create_superuser(
            username="bioregion-admin", email="region-admin@example.com", password="test-password", full_name="Admin"
        )
        cls.staff = User.objects.create_user(username="bioregion-staff", is_staff=True)
        cls.region = Bioregion.objects.create(title="Unique Region", created_by=cls.admin, view_members=True)
        cls.location = Location.objects.create(title="Garden", created_by=cls.admin)
        cls.location.bioregions.add(cls.region)

    def set_active(self, capability, active):
        response = self.client.post(
            reverse("core:capability_activation", args=[capability]),
            {"action": "activate" if active else "deactivate"},
        )
        self.assertEqual(response.status_code, 302)

    def test_locations_and_bioregions_combinations(self):
        self.client.force_login(self.admin)
        for locations, bioregions in ((True, True), (True, False), (False, True), (False, False), (True, True)):
            with self.subTest(locations=locations, bioregions=bioregions):
                self.set_active("locations", locations)
                self.set_active("bioregions", bioregions)
                self.assertEqual(self.client.get(reverse("location_list")).status_code, 200 if locations else 404)
                self.assertEqual(self.client.get(reverse("bioregion_list")).status_code, 200 if bioregions else 404)
                if locations:
                    detail = self.client.get(reverse("location_detail", args=[self.location.pk]))
                    self.assertEqual(self.region.title in detail.content.decode(), bioregions)
                    form = self.client.get(reverse("location_edit", args=[self.location.pk])).context["form"]
                    self.assertEqual("bioregions" in form.fields, bioregions)
                self.assertTrue(self.location.bioregions.filter(pk=self.region.pk).exists())

    def test_hidden_relationships_survive_edits_and_reactivation(self):
        community = Community.objects.create(title="Organization", created_by=self.admin)
        project = Project.objects.create(title="Move", created_by=self.admin)
        commons = Commons.objects.create(title="Commons", created_by=self.admin, bioregion=self.region)
        challenge = Challenge.objects.create(title="Challenge", created_by=self.admin, related_bioregion=self.region)
        story = Story.objects.create(title="Story", created_by=self.admin)
        for obj, field in ((community, "bioregions"), (project, "bioregions"), (self.admin, "user_bioregions")):
            getattr(obj, field).add(self.region)
        content_type = ContentType.objects.get_for_model(self.region)
        attachment = StoryAttachment.objects.create(story=story, content_type=content_type, object_id=self.region.pk)
        bookmark = Bookmark.objects.create(user=self.admin, content_type=content_type, object_id=self.region.pk)
        permission = ObjectPermission.objects.create(
            user=self.staff, action="view", content_type=content_type, object_id=self.region.pk
        )

        self.client.force_login(self.admin)
        self.set_active("bioregions", False)
        self.assertEqual(self.client.get(reverse("bioregion_detail", args=[self.region.pk])).status_code, 404)
        self.assertNotContains(self.client.get(reverse("core:home")), "View Bioregions")
        self.assertNotContains(self.client.get(reverse("bookmark_list")), self.region.title)
        self.assertNotContains(self.client.get(reverse("story_detail", args=[story.pk])), self.region.title)
        self.assertEqual(self.client.get(reverse("story_attachment_options"), {"type": "bioregion"}).json()["results"], [])
        self.assertEqual(self.client.post(reverse("bookmark_toggle", args=["bioregions", "bioregion", self.region.pk])).status_code, 404)
        for route, obj in (("commons_detail", commons), ("community_detail", community), ("move_detail", project), ("challenge_detail", challenge)):
            self.assertNotContains(self.client.get(reverse(route, args=[obj.pk])), self.region.title)
        for route, obj, field in (
            ("location_edit", self.location, "bioregions"), ("community_edit", community, "bioregions"),
            ("move_edit", project, "bioregions"), ("commons_edit", commons, "bioregion"),
            ("challenge_edit", challenge, "related_bioregion"), ("user_edit", self.admin, "user_bioregions"),
        ):
            self.assertNotContains(self.client.get(reverse(route, args=[obj.pk])), f'name="{field}"')

        forms = (
            (LocationForm, self.location, {"title": "Edited garden"}, "bioregions"),
            (CommunityForm, community, {"title": "Edited organization"}, "bioregions"),
            (ProjectForm, project, {"title": "Edited move", "phase": "unknown", "state": "unknown", "time_precision": "none"}, "bioregions"),
            (CommonsForm, commons, {"title": "Edited commons"}, "bioregion"),
            (ChallengeForm, challenge, {"title": "Edited challenge", "level": "0"}, "related_bioregion"),
            (UserForm, self.admin, {"username": self.admin.username, "email": self.admin.email, "full_name": "Edited admin"}, "user_bioregions"),
        )
        for form_class, obj, data, field in forms:
            with self.subTest(form=form_class.__name__):
                submitted = QueryDict(mutable=True)
                submitted.update({**data, field: str(self.region.pk)})
                form = form_class(submitted, instance=obj, current_user=self.admin)
                self.assertNotIn(field, form.fields)
                self.assertTrue(form.is_valid(), form.errors)
                form.save()
                obj.refresh_from_db()
                relation = getattr(obj, field)
                if field in ("bioregion", "related_bioregion"):
                    self.assertEqual(relation.pk, self.region.pk)
                else:
                    self.assertTrue(relation.filter(pk=self.region.pk).exists())

        response = self.client.post(reverse("story_edit", args=[story.pk]), {
            "title": story.title, "created_by": self.admin.pk, "time_precision": "none", "attachment_targets": "",
        })
        self.assertEqual(response.status_code, 302)
        for obj in (self.region, attachment, bookmark, permission):
            obj.refresh_from_db()
        self.set_active("bioregions", True)
        self.assertContains(self.client.get(reverse("story_detail", args=[story.pk])), self.region.title)
        self.assertContains(self.client.get(reverse("bookmark_list")), self.region.title)

    def test_invitations_and_onboarding_without_bioregions(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.post(reverse("invite_create")).status_code, 302)
        self.assertFalse(UserInvite.objects.exists())
        self.set_active("bioregions", False)
        response = self.client.get(reverse("user_detail", args=[self.admin.pk]))
        self.assertNotContains(response, 'name="bioregion"')
        self.assertContains(response, "Generate Invite")
        self.assertEqual(self.client.post(reverse("invite_create"), {"bioregion": self.region.pk}).status_code, 302)
        self.assertIsNone(UserInvite.objects.get(inviter=self.admin).bioregion_id)

        self.admin.user_bioregions.add(self.region)
        self.admin.onboarding_status = self.admin.ONBOARDING_IN_PROGRESS
        self.admin.onboarding_step = "place"
        self.admin.save(update_fields=["onboarding_status", "onboarding_step"])
        response = self.client.get(reverse("onboarding"))
        self.assertNotContains(response, "Request a new bioregion")
        self.assertContains(response, "Home location")
        response = self.client.post(reverse("onboarding"), {
            "action_save": "place", "home_location_title": "Home",
            "user_bioregions": self.region.pk, "requested_bioregion_title": "Hidden request",
        })
        self.assertEqual(response.status_code, 302)
        self.assertTrue(self.admin.user_bioregions.filter(pk=self.region.pk).exists())
        self.assertFalse(BioregionRequest.objects.exists())
        self.assertEqual(self.admin.onboarding_home_location.title, "Home")

    def test_existing_invitation_roles_remain_in_force_without_bioregions(self):
        User = get_user_model()
        inviter = User.objects.create_user(username="inviter", invite_role=User.INVITE_ROLE_INVITE)
        member = User.objects.create_user(username="not-an-inviter")
        self.client.force_login(self.admin)
        self.set_active("bioregions", False)
        self.client.force_login(member)
        self.assertEqual(self.client.post(reverse("invite_create")).status_code, 403)
        self.client.force_login(inviter)
        self.assertEqual(self.client.post(reverse("invite_create")).status_code, 302)
        self.assertIsNone(UserInvite.objects.get(inviter=inviter).bioregion_id)

    def test_existing_invitation_retains_its_region_when_redeemed(self):
        invite = UserInvite.objects.create(token="existing-token", inviter=self.admin, bioregion=self.region)
        self.client.force_login(self.admin)
        self.set_active("bioregions", False)
        self.client.logout()
        response = self.client.post(reverse("register_with_token", args=[invite.token]), {
            "username": "invited-person", "email": "invited@example.com", "full_name": "Invited Person",
            "password": "test-password", "confirm_password": "test-password",
        })
        self.assertEqual(response.status_code, 302)
        invite.refresh_from_db()
        self.assertEqual(invite.bioregion_id, self.region.pk)
        self.assertTrue(invite.invited_user.user_bioregions.filter(pk=self.region.pk).exists())

    def test_api_hides_bioregions_and_preserves_links_on_update(self):
        community = Community.objects.create(title="Organization", created_by=self.admin)
        community.bioregions.add(self.region)
        self.client.force_login(self.admin)
        self.set_active("bioregions", False)
        api = APIClient()
        api.force_authenticate(self.admin)
        self.assertEqual(api.get(reverse("bioregion-list")).status_code, 404)
        self.assertEqual(api.post(reverse("bioregion-list"), {"title": "Blocked"}, format="json").status_code, 404)
        for serializer_class, obj, hidden in (
            (UserSerializer, self.admin, ("user_bioregions",)),
            (CommunitySerializer, community, ("bioregions", "bioregions_detail")),
            (ProjectSerializer, Project.objects.create(title="Move"), ("bioregions",)),
            (ChallengeSerializer, Challenge.objects.create(title="Challenge", related_bioregion=self.region), ("related_bioregion", "related_bioregion_detail")),
        ):
            serializer = serializer_class(instance=obj)
            for field in hidden:
                self.assertNotIn(field, serializer.fields)
        rejected = CommunitySerializer(community, data={"bioregions": []}, partial=True)
        self.assertFalse(rejected.is_valid())
        self.assertIn("bioregions", rejected.errors)
        serializer = CommunitySerializer(community, data={"title": "Updated"}, partial=True)
        self.assertTrue(serializer.is_valid(), serializer.errors)
        serializer.save()
        self.assertTrue(community.bioregions.filter(pk=self.region.pk).exists())

    def test_challenges_without_bioregions_remain_visible_to_their_creator(self):
        creator = get_user_model().objects.create_user(username="challenge-creator")
        other = get_user_model().objects.create_user(username="challenge-other")
        challenge = Challenge.objects.create(title="Unregional challenge", created_by=creator)
        self.client.force_login(self.admin)
        self.set_active("bioregions", False)
        self.client.force_login(creator)
        self.assertContains(self.client.get(reverse("challenge_list")), challenge.title)
        self.client.force_login(other)
        self.assertNotContains(self.client.get(reverse("challenge_list")), challenge.title)
        self.client.force_login(self.admin)
        self.set_active("bioregions", True)
        self.client.force_login(creator)
        self.assertContains(self.client.get(reverse("challenge_list")), challenge.title)

    def test_story_retains_attachments_when_all_three_are_inactive(self):
        capital = Capital.objects.create(title="Natural capital")
        story = Story.objects.create(title="Three connections", created_by=self.admin)
        attachments = [
            StoryAttachment.objects.create(
                story=story, content_type=ContentType.objects.get_for_model(obj), object_id=obj.pk
            )
            for obj in (self.region, self.location, capital)
        ]
        self.client.force_login(self.admin)
        for capability in ("capitals", "locations", "bioregions"):
            self.set_active(capability, False)
        self.assertEqual(self.client.post(reverse("story_edit", args=[story.pk]), {
            "title": story.title, "created_by": self.admin.pk, "time_precision": "none", "attachment_targets": "",
        }).status_code, 302)
        for attachment in attachments:
            attachment.refresh_from_db()
        for capability in ("capitals", "locations", "bioregions"):
            self.set_active(capability, True)
        response = self.client.get(reverse("story_detail", args=[story.pk]))
        for obj in (self.region, self.location, capital):
            self.assertContains(response, obj.title)

    def test_only_superusers_can_manage_bioregions(self):
        url = reverse("core:capability_activation", args=["bioregions"])
        self.client.force_login(self.staff)
        self.assertEqual(self.client.post(url, {"action": "deactivate"}).status_code, 403)
        self.assertFalse(CapabilityState.objects.filter(capability_id="bioregions").exists())
        self.client.force_login(self.admin)
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.admin)
        self.assertEqual(csrf_client.post(url, {"action": "deactivate"}).status_code, 403)
        self.assertEqual(self.client.get(url).status_code, 405)


class ChallengesActivationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.admin = User.objects.create_superuser(
            username="challenges-admin", email="challenges@example.com",
            password="test-password", full_name="Admin",
        )
        cls.staff = User.objects.create_user(username="challenges-staff", is_staff=True)
        cls.region = Bioregion.objects.create(title="Region", created_by=cls.admin, view_members=True)
        cls.challenge = Challenge.objects.create(
            title="Distinct Challenge", created_by=cls.admin, related_bioregion=cls.region
        )

    def set_active(self, capability, active):
        response = self.client.post(
            reverse("core:capability_activation", args=[capability]),
            {"action": "activate" if active else "deactivate"},
        )
        self.assertEqual(response.status_code, 302)

    def test_staff_can_view_but_only_superusers_can_change_activation(self):
        url = reverse("core:capability_activation", args=["challenges"])
        self.client.force_login(self.staff)
        catalog = self.client.get(reverse("core:capability_list"))
        entry = next(entry for entry in catalog.context["capabilities"] if entry["capability"].id == "challenges")
        self.assertTrue(entry["managed"])
        self.assertTrue(entry["active"])
        self.assertTrue(next(i for i in entry["integrations"] if i["details"].target == "bioregions")["catalogued"])
        self.assertEqual(self.client.post(url, {"action": "deactivate"}).status_code, 403)
        self.assertFalse(CapabilityState.objects.filter(capability_id="challenges").exists())
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(url).status_code, 405)
        self.assertEqual(self.client.post(url, {"action": "invalid"}).status_code, 400)
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.admin)
        self.assertEqual(csrf_client.post(url, {"action": "deactivate"}).status_code, 403)

    def test_challenges_and_bioregions_combinations(self):
        self.client.force_login(self.admin)
        for challenges, bioregions in ((True, True), (True, False), (False, True), (False, False), (True, True)):
            with self.subTest(challenges=challenges, bioregions=bioregions):
                self.set_active("challenges", challenges)
                self.set_active("bioregions", bioregions)
                self.assertEqual(self.client.get(reverse("challenge_list")).status_code, 200 if challenges else 404)
                self.assertEqual(self.client.get(reverse("bioregion_list")).status_code, 200 if bioregions else 404)
                if challenges:
                    response = self.client.get(reverse("challenge_edit", args=[self.challenge.pk]))
                    self.assertEqual("related_bioregion" in response.context["form"].fields, bioregions)
                if bioregions:
                    response = self.client.get(reverse("bioregion_detail", args=[self.region.pk]), {"tab": "challenges"})
                    self.assertEqual(self.challenge.title in response.content.decode(), challenges)
                    self.assertEqual('data-tab="challenges"' in response.content.decode(), challenges)
                    if not challenges:
                        self.assertEqual(response.context["active_tab"], "details")
                        self.assertNotContains(response, "Import Challenges")
                if not (challenges and bioregions):
                    response = self.client.post(
                        reverse("bioregion_challenge_import", args=[self.region.pk]),
                        {"challenge_import_json": '{"challenges": [{"title": "Blocked"}]}'},
                    )
                    self.assertEqual(response.status_code, 404)
                    self.assertFalse(Challenge.objects.filter(title="Blocked").exists())
                self.challenge.refresh_from_db()
                self.assertEqual(self.challenge.related_bioregion_id, self.region.pk)

        response = self.client.post(
            reverse("bioregion_challenge_import", args=[self.region.pk]),
            {"challenge_import_json": '{"challenges": [{"title": "Imported"}]}'},
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Challenge.objects.filter(title="Imported", related_bioregion=self.region).exists())

    def test_deactivation_preserves_story_attachments_bookmarks_and_permissions(self):
        story = Story.objects.create(title="Connected story", created_by=self.admin)
        challenge_type = ContentType.objects.get_for_model(self.challenge)
        attachment = StoryAttachment.objects.create(
            story=story, content_type=challenge_type, object_id=self.challenge.pk, attachment_context="Context"
        )
        bookmark = Bookmark.objects.create(user=self.admin, content_type=challenge_type, object_id=self.challenge.pk)
        permission = ObjectPermission.objects.create(
            user=self.staff, content_type=challenge_type, object_id=self.challenge.pk, action="view"
        )
        region_attachment = StoryAttachment.objects.create(
            story=story, content_type=ContentType.objects.get_for_model(self.region), object_id=self.region.pk
        )
        self.client.force_login(self.admin)
        self.set_active("challenges", False)
        self.set_active("bioregions", False)
        for route in ("challenge_list", "challenge_create"):
            self.assertEqual(self.client.get(reverse(route)).status_code, 404)
        for route in ("challenge_detail", "challenge_edit", "challenge_delete"):
            self.assertEqual(self.client.get(reverse(route, args=[self.challenge.pk])).status_code, 404)
        self.assertNotContains(self.client.get(reverse("bookmark_list")), self.challenge.title)
        self.assertEqual(self.client.post(reverse("bookmark_toggle", args=["challenges", "challenge", self.challenge.pk])).status_code, 404)
        self.assertNotContains(self.client.get(reverse("story_detail", args=[story.pk])), self.challenge.title)
        self.assertEqual(self.client.get(reverse("story_attachment_options"), {"type": "challenge"}).json()["results"], [])
        self.assertEqual(self.client.get(reverse("story_create"), {
            "attach_to_type": "challenges.challenge", "attach_to_id": self.challenge.pk,
        }).status_code, 404)
        edit_url = reverse("story_edit", args=[story.pk])
        self.assertNotContains(self.client.get(edit_url), 'value="challenge"')
        rejected = self.client.post(edit_url, {
            "title": story.title, "created_by": self.admin.pk, "time_precision": "none",
            "attachment_targets": f"challenges.challenge:{self.challenge.pk}",
        })
        self.assertEqual(rejected.status_code, 200)
        self.assertEqual(self.client.post(edit_url, {
            "title": story.title, "created_by": self.admin.pk, "time_precision": "none",
            "attachment_targets": "",
        }).status_code, 302)
        for obj in (self.challenge, attachment, region_attachment, bookmark, permission):
            obj.refresh_from_db()
        self.set_active("challenges", True)
        self.set_active("bioregions", True)
        self.assertContains(self.client.get(reverse("story_detail", args=[story.pk])), self.challenge.title)
        self.assertContains(self.client.get(reverse("story_detail", args=[story.pk])), self.region.title)
        self.assertContains(self.client.get(reverse("bookmark_list")), self.challenge.title)

    def test_api_unavailable_while_inactive(self):
        self.client.force_login(self.admin)
        self.set_active("challenges", False)
        api = APIClient()
        api.force_authenticate(self.admin)
        self.assertEqual(api.get(reverse("challenge-list")).status_code, 404)
        self.assertEqual(api.post(reverse("challenge-list"), {"title": "Blocked"}, format="json").status_code, 404)
        self.assertFalse(Challenge.objects.filter(title="Blocked").exists())
        self.set_active("challenges", True)
        response = api.get(reverse("challenge-list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.challenge.title)


class MetacrisisFacetsActivationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.admin = User.objects.create_superuser(
            username="facet-admin", email="facet@example.com", password="test-password", full_name="Admin"
        )
        cls.staff = User.objects.create_user(username="facet-staff", is_staff=True)
        cls.facet = Metacrisis_facet.objects.create(title="Earth Erosion", image_path="facet.png")
        cls.region = Bioregion.objects.create(title="Facet Region", created_by=cls.admin, view_members=True)
        cls.challenge = Challenge.objects.create(
            title="Facet Challenge", related_facet=cls.facet, related_bioregion=cls.region, created_by=cls.admin
        )
        cls.admin.user_metacrisis_facets.add(cls.facet)

    def set_active(self, capability, active):
        response = self.client.post(
            reverse("core:capability_activation", args=[capability]),
            {"action": "activate" if active else "deactivate"},
        )
        self.assertEqual(response.status_code, 302)

    def test_staff_catalog_and_superuser_activation(self):
        self.client.force_login(self.staff)
        response = self.client.get(reverse("core:capability_list"))
        entry = next(item for item in response.context["capabilities"] if item["capability"].id == "metacrisis_facets")
        self.assertTrue(entry["managed"])
        self.assertTrue(entry["active"])
        self.assertTrue(any(item["source"] == "challenges" for item in entry["integrated_by"]))
        self.assertContains(response, "Metacrisis Facets")
        url = reverse("core:capability_activation", args=["metacrisis_facets"])
        self.assertEqual(self.client.post(url, {"action": "deactivate"}).status_code, 403)
        self.assertFalse(CapabilityState.objects.filter(capability_id="metacrisis_facets").exists())
        csrf = Client(enforce_csrf_checks=True)
        csrf.force_login(self.admin)
        self.assertEqual(csrf.post(url, {"action": "deactivate"}).status_code, 403)

    def test_routes_ui_forms_and_api_preserve_links(self):
        self.client.force_login(self.admin)
        self.set_active("metacrisis_facets", False)
        for route in ("metacrisis_facet_list", "metacrisis_facet_create"):
            self.assertEqual(self.client.get(reverse(route)).status_code, 404)
        for route in ("metacrisis_facet_detail", "metacrisis_facet_edit", "metacrisis_facet_delete"):
            self.assertEqual(self.client.get(reverse(route, args=[self.facet.pk])).status_code, 404)
        for route in ("core:home", "challenge_list"):
            self.assertNotContains(self.client.get(reverse(route)), "facet.png")
        for route, obj in (
            ("challenge_detail", self.challenge), ("bioregion_detail", self.region),
            ("user_detail", self.admin), ("user_character", self.admin),
        ):
            self.assertNotContains(self.client.get(reverse(route, args=[obj.pk])), self.facet.title)
        region_page = self.client.get(reverse("bioregion_detail", args=[self.region.pk]))
        self.assertNotContains(region_page, 'id="challenge-facet-filter"')
        self.assertNotContains(region_page, 'data-facet="')
        self.assertNotContains(self.client.get(reverse("user_edit", args=[self.admin.pk])), 'name="user_metacrisis_facets"')
        self.assertNotContains(self.client.get(reverse("challenge_edit", args=[self.challenge.pk])), 'name="related_facet"')

        for form_class, obj, data, field in (
            (ChallengeForm, self.challenge, {"title": "Edited challenge", "level": "0"}, "related_facet"),
            (UserForm, self.admin, {"username": self.admin.username, "email": self.admin.email, "full_name": "Edited admin"}, "user_metacrisis_facets"),
        ):
            form = form_class(data, instance=obj, current_user=self.admin)
            self.assertNotIn(field, form.fields)
            self.assertTrue(form.is_valid(), form.errors)
            form.save()
        self.challenge.refresh_from_db()
        self.assertEqual(self.challenge.related_facet_id, self.facet.pk)
        self.assertTrue(self.admin.user_metacrisis_facets.filter(pk=self.facet.pk).exists())
        for serializer_class, obj, field, update in (
            (UserSerializer, self.admin, "user_metacrisis_facets", {"full_name": "API admin"}),
            (ChallengeSerializer, self.challenge, "related_facet", {"title": "API challenge"}),
        ):
            serializer = serializer_class(obj, data=update, partial=True)
            self.assertNotIn(field, serializer.fields)
            self.assertTrue(serializer.is_valid(), serializer.errors)
            serializer.save()
            rejected = serializer_class(obj, data={field: None}, partial=True)
            self.assertFalse(rejected.is_valid())
            self.assertIn(field, rejected.errors)
        self.assertNotIn("related_facet_detail", ChallengeSerializer(self.challenge).fields)
        self.set_active("bioregions", False)
        serializer = ChallengeSerializer(self.challenge)
        self.assertNotIn("related_facet", serializer.fields)
        self.assertNotIn("related_bioregion", serializer.fields)
        self.set_active("bioregions", True)
        self.challenge.refresh_from_db()
        self.assertEqual(self.challenge.related_facet_id, self.facet.pk)
        self.assertTrue(self.admin.user_metacrisis_facets.filter(pk=self.facet.pk).exists())
        self.set_active("metacrisis_facets", True)
        self.assertContains(self.client.get(reverse("challenge_detail", args=[self.challenge.pk])), self.facet.title)
        self.assertContains(self.client.get(reverse("user_character", args=[self.admin.pk])), self.facet.title)
        self.assertIn("related_facet", ChallengeSerializer(self.challenge).fields)

    def test_import_preserves_links_and_rejects_explicit_facet_fields(self):
        self.client.force_login(self.admin)
        self.set_active("metacrisis_facets", False)
        detail = self.client.get(reverse("bioregion_detail", args=[self.region.pk]))
        self.assertNotContains(detail, '"facet_title"')
        url = reverse("bioregion_challenge_import", args=[self.region.pk])
        payload = {"challenges": [{"title": self.challenge.title, "description": "Updated"}]}
        self.assertEqual(self.client.post(url, {"challenge_import_json": json.dumps(payload)}).status_code, 302)
        self.challenge.refresh_from_db()
        self.assertEqual(self.challenge.description, "Updated")
        self.assertEqual(self.challenge.related_facet_id, self.facet.pk)
        for value in ("Earth Erosion", "", None):
            payload["challenges"][0].update(description="Must not save", facet_title=value)
            response = self.client.post(url, {"challenge_import_json": json.dumps(payload)}, follow=True)
            self.assertContains(response, "facet_title is unavailable")
            self.challenge.refresh_from_db()
            self.assertEqual(self.challenge.description, "Updated")
            self.assertEqual(self.challenge.related_facet_id, self.facet.pk)
        self.set_active("metacrisis_facets", True)
        payload["challenges"][0]["facet_title"] = "Earth Erosion"
        self.client.post(url, {"challenge_import_json": json.dumps(payload)})
        self.challenge.refresh_from_db()
        self.assertEqual(self.challenge.description, "Must not save")
        self.assertEqual(self.challenge.related_facet_id, self.facet.pk)

    def test_story_attachments_bookmarks_and_permissions_survive(self):
        story = Story.objects.create(title="Facet story", created_by=self.admin)
        relation = UserMetacrisisFacet.objects.get(user=self.admin, metacrisis_facet=self.facet)
        attachments = [StoryAttachment.objects.create(
            story=story, content_type=ContentType.objects.get_for_model(self.facet), object_id=self.facet.pk
        )]
        attachments.append(StoryAttachment.objects.create(
            story=story, content_type=ContentType.objects.get_for_model(relation), object_id=relation.pk
        ))
        facet_type = ContentType.objects.get_for_model(self.facet)
        bookmark = Bookmark.objects.create(user=self.admin, content_type=facet_type, object_id=self.facet.pk)
        permission = ObjectPermission.objects.create(
            user=self.staff, content_type=facet_type, object_id=self.facet.pk, action="view"
        )
        self.client.force_login(self.admin)
        self.set_active("metacrisis_facets", False)
        self.assertNotContains(self.client.get(reverse("bookmark_list")), self.facet.title)
        self.assertNotContains(self.client.get(reverse("story_detail", args=[story.pk])), self.facet.title)
        self.assertNotContains(self.client.get(reverse("story_edit", args=[story.pk])), 'value="metacrisis_facet"')
        self.assertEqual(self.client.get(reverse("story_attachment_options"), {"type": "metacrisis_facet"}).json()["results"], [])
        self.assertEqual(self.client.post(reverse("bookmark_toggle", args=["metacrisis_facets", "metacrisis_facet", self.facet.pk])).status_code, 404)
        for model, obj in (("metacrisis_facet", self.facet), ("usermetacrisisfacet", relation)):
            self.assertEqual(self.client.get(reverse("story_create"), {
                "attach_to_type": f"metacrisis_facets.{model}", "attach_to_id": obj.pk,
            }).status_code, 404)
            response = self.client.post(reverse("story_edit", args=[story.pk]), {
                "title": "Rejected story update", "created_by": self.admin.pk, "time_precision": "none",
                "attachment_targets": f"metacrisis_facets.{model}:{obj.pk}",
            })
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, "Capability is inactive")
            story.refresh_from_db()
            self.assertEqual(story.title, "Facet story")
        self.assertEqual(self.client.post(reverse("story_edit", args=[story.pk]), {
            "title": story.title, "created_by": self.admin.pk, "time_precision": "none", "attachment_targets": "",
        }).status_code, 302)
        for obj in (*attachments, bookmark, permission, relation):
            obj.refresh_from_db()
        self.set_active("metacrisis_facets", True)
        self.assertContains(self.client.get(reverse("story_detail", args=[story.pk])), self.facet.title)
        self.assertContains(self.client.get(reverse("bookmark_list")), self.facet.title)
        self.assertContains(self.client.get(reverse("user_character", args=[self.admin.pk])), story.title)

    def test_onboarding_skips_inactive_section_and_retains_progress(self):
        self.admin.onboarding_status = self.admin.ONBOARDING_IN_PROGRESS
        self.admin.onboarding_step = "metacrisis"
        self.admin.onboarding_completed_sections = ["character"]
        self.admin.onboarding_skipped_sections = ["character"]
        self.admin.save()
        self.client.force_login(self.admin)
        self.set_active("metacrisis_facets", False)
        response = self.client.get(reverse("onboarding"))
        self.assertEqual(response.context["current_section"], "pitfalls")
        self.assertNotContains(response, 'data-tab="metacrisis"')
        self.assertContains(response, "Story about an experience")
        self.assertEqual(self.client.post(reverse("onboarding"), {"action_save": "metacrisis"}).status_code, 302)
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.onboarding_step, "metacrisis")
        self.assertTrue(self.admin.user_metacrisis_facets.filter(pk=self.facet.pk).exists())
        self.set_active("metacrisis_facets", True)
        self.assertEqual(self.client.get(reverse("onboarding")).context["current_section"], "metacrisis")
        self.set_active("metacrisis_facets", False)
        response = self.client.post(reverse("onboarding"), {"action_finish": "reflect"})
        self.assertEqual(response.status_code, 302)
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.onboarding_status, self.admin.ONBOARDING_COMPLETED)
        self.assertNotIn("metacrisis", self.admin.onboarding_completed_sections)
        self.assertTrue(self.admin.user_metacrisis_facets.filter(pk=self.facet.pk).exists())
        move = Project.objects.get(orientation_user=self.admin)
        self.assertEqual(move.steps.order_by("order").first().title, "Write a story about an experience")

    def test_onboarding_requires_facets_and_keeps_reflect_step_when_active(self):
        self.admin.onboarding_status = self.admin.ONBOARDING_IN_PROGRESS
        self.admin.onboarding_step = "activity"
        self.admin.onboarding_skipped_sections = ["character"]
        self.admin.save()
        self.client.force_login(self.admin)
        response = self.client.post(reverse("onboarding"), {"action_finish": "reflect"})
        self.assertContains(response, "Choose at least one option in: Metacrisis")
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.onboarding_status, self.admin.ONBOARDING_IN_PROGRESS)
        response = self.client.post(reverse("onboarding"), {
            "action_finish": "reflect", "user_metacrisis_facets": self.facet.pk,
        })
        self.assertEqual(response.status_code, 302)
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.onboarding_status, self.admin.ONBOARDING_COMPLETED)
        move = Project.objects.get(orientation_user=self.admin)
        self.assertEqual(move.steps.order_by("order").first().title, "Write a story tagged to a Metacrisis facet")

    def test_facets_and_challenges_activation_combinations(self):
        self.client.force_login(self.admin)
        for facets, challenges in ((True, True), (False, True), (True, False), (False, False), (True, True)):
            with self.subTest(facets=facets, challenges=challenges):
                self.set_active("metacrisis_facets", facets)
                self.set_active("challenges", challenges)
                self.assertEqual(self.client.get(reverse("metacrisis_facet_list")).status_code, 200 if facets else 404)
                self.assertEqual(self.client.get(reverse("challenge_list")).status_code, 200 if challenges else 404)
                if challenges:
                    form = self.client.get(reverse("challenge_edit", args=[self.challenge.pk])).context["form"]
                    self.assertEqual("related_facet" in form.fields, facets)
                self.challenge.refresh_from_db()
                self.assertEqual(self.challenge.related_facet_id, self.facet.pk)
