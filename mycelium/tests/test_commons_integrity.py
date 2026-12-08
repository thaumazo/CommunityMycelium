from importlib import import_module
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.messages import get_messages
from django.db import IntegrityError, connection, models, transaction
from django.test import TestCase
from django.urls import reverse

from apps.commons.models import Commons, CommonsApplication, CommonsInvite


class PendingApplicationFixture(models.Model):
    commons_id = models.BigIntegerField()
    applicant_id = models.BigIntegerField()
    status = models.CharField(max_length=16)

    class Meta:
        app_label = "tests"
        db_table = "mycelium_test_pending_applications"
        managed = False


class PendingInviteFixture(models.Model):
    commons_id = models.BigIntegerField()
    invited_user_id = models.BigIntegerField()
    status = models.CharField(max_length=16)

    class Meta:
        app_label = "tests"
        db_table = "mycelium_test_pending_invites"
        managed = False


class CommonsPendingIntegrityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(username="pending-user")
        cls.other_user = get_user_model().objects.create_user(username="other-pending-user")
        cls.commons = Commons.objects.create(title="Pending Commons")
        cls.other_commons = Commons.objects.create(title="Other Commons")

    def test_pending_uniqueness_and_history(self):
        for model, user_field, resolved_status in (
            (CommonsApplication, "applicant", CommonsApplication.STATUS_APPROVED),
            (CommonsInvite, "invited_user", CommonsInvite.STATUS_ACCEPTED),
        ):
            with self.subTest(model=model.__name__):
                values = {"commons": self.commons, user_field: self.user}
                first = model.objects.create(**values)
                with self.assertRaises(IntegrityError), transaction.atomic():
                    model.objects.create(**values)

                model.objects.create(commons=self.commons, **{user_field: self.other_user})
                model.objects.create(commons=self.other_commons, **{user_field: self.user})
                first.status = resolved_status
                first.save(update_fields=["status"])
                historical = model.objects.create(**values, status=resolved_status)
                model.objects.create(**values)

                with self.assertRaises(IntegrityError), transaction.atomic():
                    historical.status = "pending"
                    historical.save(update_fields=["status"])
                historical.refresh_from_db()
                self.assertEqual(historical.status, resolved_status)
                self.assertEqual(model.objects.filter(**values, status=resolved_status).count(), 2)

    def test_application_created_after_precheck_is_not_duplicated(self):
        self.commons.view_members = True
        self.commons.save(update_fields=["view_members"])
        existing = CommonsApplication.objects.create(
            commons=self.commons, applicant=self.user, note="Original note"
        )
        self.client.force_login(self.user)
        with patch("apps.commons.views.CommonsApplication.objects.filter") as precheck:
            precheck.return_value.exists.return_value = False
            response = self.client.post(
                reverse("commons_apply", args=[self.commons.pk]), {"note": "Second note"}
            )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(CommonsApplication.objects.filter(commons=self.commons).count(), 1)
        existing.refresh_from_db()
        self.assertEqual(existing.note, "Original note")
        self.assertTrue(
            any("already have a pending application" in str(message)
                for message in get_messages(response.wsgi_request))
        )

    def test_migration_preflight_reports_duplicate_groups(self):
        migration = import_module(
            "apps.commons.migrations."
            "0002_remove_commonsapplication_unique_pending_commons_application_and_more"
        )
        fixtures = {
            "CommonsApplication": PendingApplicationFixture,
            "CommonsInvite": PendingInviteFixture,
        }
        apps = SimpleNamespace(get_model=lambda app_label, model_name: fixtures[model_name])
        schema_editor = SimpleNamespace(connection=connection)
        with connection.cursor() as cursor:
            cursor.execute(
                "CREATE TEMPORARY TABLE mycelium_test_pending_applications "
                "(id bigint PRIMARY KEY, commons_id bigint, applicant_id bigint, status varchar(16))"
            )
            cursor.execute(
                "CREATE TEMPORARY TABLE mycelium_test_pending_invites "
                "(id bigint PRIMARY KEY, commons_id bigint, invited_user_id bigint, status varchar(16))"
            )
        try:
            for fixture, user_field in (
                (PendingApplicationFixture, "applicant_id"),
                (PendingInviteFixture, "invited_user_id"),
            ):
                for pk in (1, 2):
                    fixture.objects.create(
                        id=pk, commons_id=1, status="pending", **{user_field: 1}
                    )
                fixture.objects.create(
                    id=3, commons_id=1, status="declined", **{user_field: 1}
                )
            with self.assertRaisesRegex(
                RuntimeError, r"CommonsApplication: 1 duplicate group.*CommonsInvite: 1 duplicate group"
            ):
                migration.check_pending_duplicates(apps, schema_editor)

            PendingApplicationFixture.objects.filter(pk=2).update(status="declined")
            PendingInviteFixture.objects.filter(pk=2).update(status="declined")
            migration.check_pending_duplicates(apps, schema_editor)
        finally:
            with connection.cursor() as cursor:
                drop = "DROP TEMPORARY TABLE" if connection.vendor == "mysql" else "DROP TABLE"
                cursor.execute(f"{drop} mycelium_test_pending_applications")
                cursor.execute(f"{drop} mycelium_test_pending_invites")
