from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType
from django.http import QueryDict
from django.test import TestCase
from django.urls import reverse

from apps.acl.models import ObjectPermission
from apps.bioregions.models import Bioregion
from apps.bookmarks.models import Bookmark
from apps.capitals.models import Capital
from apps.commons.models import Commons, CommonsApplication
from apps.locations.forms import LocationForm
from apps.locations.models import Location
from apps.meetings.models import Meeting
from apps.projects.forms import ProjectForm
from apps.projects.models import Project, ProjectCapitalIn, ProjectCapitalOut
from apps.relationships.models import (
    Relationship,
    RelationshipInstance,
    RelationshipProposal,
)
from apps.resolutions.models import Resolution
from apps.stories.models import Story, StoryAttachment
from apps.tasks.models import Task


User = get_user_model()


class RouteSmokeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_superuser(
            username="admin", password="test-password"
        )

    def test_public_home_and_login_render(self):
        for route in ("pages:home", "login"):
            with self.subTest(route=route):
                self.assertEqual(self.client.get(reverse(route)).status_code, 200)

    def test_dashboard_redirects_anonymous_users_to_login(self):
        response = self.client.get(reverse("core:home"))
        self.assertRedirects(
            response, f'{reverse("login")}?next={reverse("core:home")}'
        )

    def test_authenticated_feature_lists_render(self):
        self.client.force_login(self.admin)
        routes = (
            "core:home",
            "user_list",
            "community_list",
            "commons_list",
            "bioregion_list",
            "location_list",
            "move_list",
            "meeting_list",
            "task_list",
            "story_list",
            "bookmark_list",
            "challenge_list",
            "relationship_list",
            "resolution_list",
            "socialrole_list",
            "maladaptive_list",
            "capital_list",
            "metacrisis_facet_list",
            "acl_content_type_list",
        )
        for route in routes:
            with self.subTest(route=route):
                self.assertEqual(self.client.get(reverse(route)).status_code, 200)

    def test_api_login_and_authenticated_profile(self):
        self.assertEqual(self.client.get(reverse("api_user_me")).status_code, 401)
        response = self.client.post(
            reverse("api_login"),
            {"username": "admin", "password": "test-password"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["access"])
        self.assertTrue(response.json()["refresh"])
        response = self.client.get(
            reverse("api_user_me"),
            HTTP_AUTHORIZATION=f'Bearer {response.json()["access"]}',
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["username"], "admin")

    def test_create_coordination_records(self):
        self.client.force_login(self.admin)
        move_form = self.client.get(reverse("move_create"))
        response = self.client.post(
            reverse("move_create"),
            {
                "form_token": move_form.context["form_token"],
                "title": "Coordinate volunteers",
                "time_precision": "none",
                "phase": "unknown",
                "state": "unknown",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Project.objects.get(title="Coordinate volunteers").created_by, self.admin)

        response = self.client.post(
            reverse("meeting_create"),
            {"title": "Planning meeting", "start_time": "2026-01-02T10:00"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Meeting.objects.get(title="Planning meeting").created_by, self.admin)

        task_form = self.client.get(reverse("task_create"))
        response = self.client.post(
            reverse("task_create"),
            {
                "form_token": task_form.context["form_token"],
                "title": "Prepare agenda",
                "status": "pending",
                "assigned_to": [self.admin.pk],
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Task.objects.get(title="Prepare agenda").assigned_to.filter(pk=self.admin.pk).exists())


class CrossCapabilityWorkflowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user(username="owner", password="test-password")
        cls.member = User.objects.create_user(username="member", password="test-password")
        cls.outsider = User.objects.create_user(username="outsider", password="test-password")

    def test_move_owner_can_edit_and_preserve_commons_visibility(self):
        project = Project.objects.create(title="My Move", created_by=self.owner)
        member_commons = Commons.objects.create(title="My Commons")
        member_commons.members.add(self.owner)
        existing_commons = Commons.objects.create(title="Previously shared Commons")
        unrelated_commons = Commons.objects.create(title="Unrelated Commons")
        project.visible_to_commons.add(existing_commons)

        self.client.force_login(self.owner)
        edit_url = reverse("move_edit", args=[project.pk])
        response = self.client.get(edit_url)
        self.assertEqual(response.status_code, 200)
        choices = response.context["form"].fields["visible_to_commons"].queryset
        self.assertEqual(
            set(choices.values_list("pk", flat=True)), {member_commons.pk, existing_commons.pk}
        )
        self.assertNotIn(unrelated_commons.pk, choices.values_list("pk", flat=True))
        response = self.client.post(edit_url, {
            "title": "Updated Move",
            "time_precision": "none",
            "phase": "unknown",
            "state": "unknown",
            "visible_to_commons": [member_commons.pk, existing_commons.pk],
        })
        self.assertRedirects(response, reverse("move_detail", args=[project.pk]))
        project.refresh_from_db()
        self.assertEqual(project.title, "Updated Move")
        self.assertEqual(
            set(project.visible_to_commons.values_list("pk", flat=True)),
            {member_commons.pk, existing_commons.pk},
        )

    def test_commons_application_requires_owner_approval(self):
        commons = Commons.objects.create(title="Test Commons", view_members=True)
        commons.owners.add(self.owner)
        self.client.force_login(self.member)
        response = self.client.post(
            reverse("commons_apply", args=[commons.pk]), {"note": "I'd like to join"}
        )
        self.assertEqual(response.status_code, 302)
        application = CommonsApplication.objects.get(commons=commons, applicant=self.member)
        self.assertEqual(application.status, CommonsApplication.STATUS_PENDING)
        self.assertFalse(commons.members.filter(pk=self.member.pk).exists())

        respond_url = reverse("commons_application_respond", args=[commons.pk, application.pk])
        self.client.force_login(self.outsider)
        self.assertEqual(self.client.post(respond_url, {"decision": "approve"}).status_code, 403)
        application.refresh_from_db()
        self.assertEqual(application.status, CommonsApplication.STATUS_PENDING)

        self.client.force_login(self.owner)
        self.assertEqual(self.client.post(respond_url, {"decision": "approve"}).status_code, 302)
        application.refresh_from_db()
        self.assertEqual(application.status, CommonsApplication.STATUS_APPROVED)
        self.assertTrue(commons.members.filter(pk=self.member.pk).exists())

    def test_relationship_proposal_only_recipient_can_accept(self):
        relationship = Relationship.objects.create(title="Collaborator", created_by=self.owner)
        resolution = Resolution.objects.create(title="Working agreement", created_by=self.owner)
        proposal = RelationshipProposal.objects.create(
            initiator=self.owner,
            from_person=self.owner,
            to_person=self.member,
            relationship_type=relationship,
            resolution=resolution,
        )
        url = reverse("relationship_proposal_detail", args=[proposal.pk])
        self.client.force_login(self.outsider)
        self.assertEqual(self.client.post(url, {"response_action": "accepted"}).status_code, 403)
        self.assertFalse(RelationshipInstance.objects.exists())

        self.client.force_login(self.member)
        self.assertEqual(self.client.post(url, {"response_action": "accepted"}).status_code, 302)
        proposal.refresh_from_db()
        self.assertEqual(proposal.status, RelationshipProposal.Status.ACCEPTED)
        instance = RelationshipInstance.objects.get()
        self.assertEqual(instance.from_person, self.owner)
        self.assertEqual(instance.to_person, self.member)
        self.assertEqual(instance.resolution, resolution)

    def test_stories_attach_to_and_filter_by_move(self):
        project = Project.objects.create(title="Test Move", created_by=self.owner)
        self.client.force_login(self.owner)
        create_url = reverse("story_create")
        form = self.client.get(create_url)
        self.assertEqual(form.status_code, 200)
        response = self.client.post(
            create_url,
            {
                "form_token": form.context["form_token"],
                "title": "Learning story",
                "text_content": "What we learned",
                "time_precision": "none",
                "attachment_targets": f"projects.project:{project.pk}",
            },
        )
        self.assertEqual(response.status_code, 302)
        story = Story.objects.get(title="Learning story")
        attachment = StoryAttachment.objects.get(story=story)
        self.assertEqual(attachment.content_object, project)
        response = self.client.get(
            reverse("story_list"), {"attached_to": f"projects.project:{project.pk}"}
        )
        self.assertContains(response, "Learning story")

    def test_commons_visibility_controls_move_access_and_bookmarks(self):
        commons = Commons.objects.create(title="Members Commons")
        commons.members.add(self.member)
        project = Project.objects.create(title="Shared Move", created_by=self.owner)
        project.visible_to_commons.add(commons)
        detail_url = reverse("move_detail", args=[project.pk])
        bookmark_url = reverse("bookmark_toggle", args=["projects", "project", project.pk])

        self.client.force_login(self.outsider)
        self.assertEqual(self.client.get(detail_url).status_code, 403)
        self.assertEqual(self.client.post(bookmark_url).status_code, 403)
        self.assertFalse(Bookmark.objects.exists())

        self.client.force_login(self.member)
        self.assertContains(self.client.get(detail_url), "Shared Move")
        self.assertEqual(self.client.post(bookmark_url).status_code, 302)
        self.assertTrue(
            Bookmark.objects.filter(
                user=self.member,
                content_type=ContentType.objects.get_for_model(project),
                object_id=project.pk,
            ).exists()
        )
        self.assertEqual(self.client.post(bookmark_url).status_code, 302)
        self.assertFalse(Bookmark.objects.filter(user=self.member).exists())

    def test_story_attachment_search_and_creation_respect_move_visibility(self):
        visible = Project.objects.create(
            title="Visible Move", created_by=self.owner, view_members=True
        )
        private = Project.objects.create(title="Private Move", created_by=self.owner)
        self.client.force_login(self.member)

        response = self.client.get(
            reverse("story_attachment_options"), {"type": "project", "q": "Move"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [result["token"] for result in response.json()["results"]],
            [f"projects.project:{visible.pk}"],
        )

        create_url = reverse("story_create")
        form = self.client.get(create_url)
        response = self.client.post(
            create_url,
            {
                "form_token": form.context["form_token"],
                "title": "Unauthorised attachment",
                "text_content": "Private context",
                "time_precision": "none",
                "attachment_targets": f"projects.project:{private.pk}",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["form"].errors)
        self.assertTrue(
            any(
                "No permission to attach story" in str(message)
                for message in response.context["messages"]
            )
        )
        self.assertFalse(Story.objects.filter(title="Unauthorised attachment").exists())

    def test_location_with_bioregion_and_capital_appears_on_region_map(self):
        region = Bioregion.objects.create(
            title="Watershed", created_by=self.owner, view_members=True
        )
        capital = Capital.objects.create(title="Natural capital")
        self.client.force_login(self.owner)
        url = reverse("location_create")
        form = self.client.get(url)
        response = self.client.post(
            url,
            {
                "form_token": form.context["form_token"],
                "title": "Community garden",
                "latitude": "49.282700",
                "longitude": "-123.120700",
                "bioregions": [region.pk],
                "capitals": [capital.pk],
                "view_members": "on",
            },
        )
        self.assertEqual(response.status_code, 302)
        location = Location.objects.get(title="Community garden")
        self.assertTrue(location.bioregions.filter(pk=region.pk).exists())
        self.assertTrue(location.location_capital_relationships.filter(capital=capital).exists())

        self.client.force_login(self.member)
        response = self.client.get(reverse("bioregion_detail", args=[region.pk]))
        self.assertEqual(response.status_code, 200)
        markers = response.context["map_locations_json"]
        self.assertEqual(len(markers), 1)
        self.assertEqual(markers[0]["title"], "Community garden")
        self.assertEqual(markers[0]["latitude"], 49.2827)
        self.assertEqual(markers[0]["longitude"], -123.1207)
        self.assertEqual(markers[0]["url"], reverse("location_detail", args=[location.pk]))

    def test_location_capitals_can_be_selected_changed_and_cleared(self):
        admin = User.objects.create_superuser(username="location-admin", password="test-password")
        first = Capital.objects.create(title="Natural capital")
        second = Capital.objects.create(title="Social capital")
        self.client.force_login(admin)

        create_url = reverse("location_create")
        create_form = self.client.get(create_url)
        response = self.client.post(
            create_url,
            {"form_token": create_form.context["form_token"], "title": "Garden",
             "capitals": [first.pk], "view_members": "on"},
        )
        location = Location.objects.get(title="Garden")
        self.assertRedirects(response, reverse("location_detail", args=[location.pk]))
        detail = self.client.get(reverse("location_detail", args=[location.pk]))
        self.assertContains(detail, "Natural capital")

        edit_url = reverse("location_edit", args=[location.pk])
        edit_form = self.client.get(edit_url)
        self.assertEqual(edit_form.context["form"].fields["capitals"].initial, [first.pk])
        response = self.client.post(
            edit_url, {"title": "Garden", "created_by": admin.pk, "capitals": [99999999]}
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("capitals", response.context["form"].errors)
        self.assertEqual(
            list(location.location_capital_relationships.values_list("capital_id", flat=True)),
            [first.pk],
        )

        self.assertRedirects(
            self.client.post(
                edit_url, {"title": "Garden", "created_by": admin.pk, "capitals": [second.pk]}
            ),
            reverse("location_detail", args=[location.pk]),
        )
        self.assertEqual(
            list(location.location_capital_relationships.values_list("capital_id", flat=True)),
            [second.pk],
        )
        self.assertRedirects(
            self.client.post(edit_url, {"title": "Garden", "created_by": admin.pk}),
            reverse("location_detail", args=[location.pk]),
        )
        self.assertFalse(location.location_capital_relationships.exists())

    def test_location_form_deferred_save_does_not_change_capitals(self):
        first = Capital.objects.create(title="Natural capital")
        second = Capital.objects.create(title="Social capital")
        location = Location.objects.create(title="Garden", created_by=self.owner)
        location.location_capital_relationships.create(capital=first)
        form = LocationForm(
            {"title": location.title, "capitals": [second.pk]},
            instance=location,
            current_user=self.owner,
        )
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.save(commit=False), location)
        self.assertEqual(
            list(location.location_capital_relationships.values_list("capital_id", flat=True)),
            [first.pk],
        )
        form.save()
        self.assertEqual(
            list(location.location_capital_relationships.values_list("capital_id", flat=True)),
            [second.pk],
        )

    def test_move_capital_edits_preserve_story_links_and_permissions(self):
        admin = User.objects.create_superuser(username="move-admin", password="test-password")
        input_capital = Capital.objects.create(title="Natural capital")
        output_capital = Capital.objects.create(title="Social capital")
        extra_capital = Capital.objects.create(title="Financial capital")
        self.client.force_login(admin)

        create_url = reverse("move_create")
        create_form = self.client.get(create_url)
        values = {
            "title": "Community Move",
            "time_precision": "none",
            "phase": "unknown",
            "state": "unknown",
            "capitals_in": [input_capital.pk],
            "capitals_out": [output_capital.pk],
        }
        response = self.client.post(
            create_url, {**values, "form_token": create_form.context["form_token"]}
        )
        project = Project.objects.get(title="Community Move")
        self.assertRedirects(response, reverse("move_detail", args=[project.pk]))
        relations = [
            ProjectCapitalIn.objects.get(project=project, capital=input_capital),
            ProjectCapitalOut.objects.get(project=project, capital=output_capital),
        ]
        attachments = []
        permissions = []
        for relation in relations:
            story = Story.objects.create(title=f"Story {relation.pk}", created_by=admin)
            content_type = ContentType.objects.get_for_model(relation)
            attachments.append(StoryAttachment.objects.create(
                story=story, content_type=content_type, object_id=relation.pk
            ))
            permissions.append(ObjectPermission.objects.create(
                user=self.member, action="view", content_type=content_type, object_id=relation.pk
            ))

        edit_url = reverse("move_edit", args=[project.pk])
        edit_form = self.client.get(edit_url)
        self.assertEqual(edit_form.context["form"].fields["capitals_in"].initial, [input_capital.pk])
        self.assertEqual(edit_form.context["form"].fields["capitals_out"].initial, [output_capital.pk])
        invalid = self.client.post(
            edit_url, {**values, "created_by": admin.pk, "capitals_in": [99999999]}
        )
        self.assertEqual(invalid.status_code, 200)
        self.assertIn("capitals_in", invalid.context["form"].errors)
        self.assertTrue(ProjectCapitalIn.objects.filter(pk=relations[0].pk).exists())
        response = self.client.post(
            edit_url,
            {**values, "created_by": admin.pk, "capitals_in": [input_capital.pk, extra_capital.pk]},
        )
        self.assertRedirects(response, reverse("move_detail", args=[project.pk]))
        for relation, attachment, permission in zip(relations, attachments, permissions):
            relation.refresh_from_db()
            attachment.refresh_from_db()
            permission.refresh_from_db()
            self.assertEqual(attachment.content_object, relation)
            self.assertEqual(permission.content_object, relation)
        self.assertTrue(ProjectCapitalIn.objects.filter(project=project, capital=extra_capital).exists())
        response = self.client.post(
            edit_url, {**values, "created_by": admin.pk, "capitals_in": [extra_capital.pk]}
        )
        self.assertRedirects(response, reverse("move_detail", args=[project.pk]))
        self.assertFalse(ProjectCapitalIn.objects.filter(pk=relations[0].pk).exists())
        self.assertTrue(ProjectCapitalOut.objects.filter(pk=relations[1].pk).exists())

    def test_move_form_deferred_save_does_not_change_capitals(self):
        admin = User.objects.create_superuser(username="deferred-move-admin", password="test-password")
        first = Capital.objects.create(title="Natural capital")
        second = Capital.objects.create(title="Social capital")
        project = Project.objects.create(title="Community Move", created_by=admin)
        ProjectCapitalIn.objects.create(project=project, capital=first)
        data = QueryDict(mutable=True)
        data.update({
            "title": project.title,
            "time_precision": "none",
            "phase": "unknown",
            "state": "unknown",
            "capitals_in": str(second.pk),
        })
        form = ProjectForm(data, instance=project, current_user=admin)
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.save(commit=False), project)
        self.assertEqual(
            list(project.project_capital_in_relationships.values_list("capital_id", flat=True)),
            [first.pk],
        )
        form.save()
        self.assertEqual(
            list(project.project_capital_in_relationships.values_list("capital_id", flat=True)),
            [second.pk],
        )

    def test_public_visibility_preview_hides_private_owned_move(self):
        project = Project.objects.create(title="Private Move", created_by=self.owner)
        detail_url = reverse("move_detail", args=[project.pk])
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(detail_url).status_code, 200)
        self.client.post(reverse("set_view_simulation"), {"mode": "public"})
        self.assertEqual(self.client.get(detail_url).status_code, 403)
        self.client.post(reverse("set_view_simulation"), {"mode": "self"})
        self.assertEqual(self.client.get(detail_url).status_code, 200)


class CapitalWorkflowTests(TestCase):
    def test_capital_management_pages_and_workflow(self):
        admin = User.objects.create_superuser(username="capital-admin", password="test-password")
        self.client.force_login(admin)

        create_url = reverse("capital_create")
        form = self.client.get(create_url)
        self.assertContains(form, "Create Capital")
        response = self.client.post(
            create_url,
            {
                "form_token": form.context["form_token"],
                "title": "Community capital",
                "description": "Original description",
            },
        )
        capital = Capital.objects.get(title="Community capital")
        self.assertRedirects(response, reverse("capital_detail", args=[capital.pk]))
        self.assertContains(self.client.get(reverse("capital_list")), capital.title)
        self.assertContains(self.client.get(reverse("capital_detail", args=[capital.pk])), "Original description")

        edit_url = reverse("capital_edit", args=[capital.pk])
        self.assertContains(self.client.get(edit_url), "Original description")
        response = self.client.post(
            edit_url, {"title": capital.title, "description": "Updated description"}
        )
        self.assertRedirects(response, reverse("capital_detail", args=[capital.pk]))
        capital.refresh_from_db()
        self.assertEqual(capital.description, "Updated description")

        delete_url = reverse("capital_delete", args=[capital.pk])
        self.assertContains(self.client.get(delete_url), capital.title)
        self.assertRedirects(self.client.post(delete_url), reverse("capital_list"))
        self.assertFalse(Capital.objects.filter(pk=capital.pk).exists())
