from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase

from apps.core.capabilities import (
    Capability,
    CapabilityError,
    check_installed_apps,
    resolve_capabilities,
)


class CapabilityDependencyTests(SimpleTestCase):
    def test_resolves_required_dependencies_once_and_not_integrations(self):
        catalog = (
            Capability("base", ("apps.base",)),
            Capability("one", ("apps.one",), requires=("base",)),
            Capability("two", ("apps.two",), requires=("base",), integrates_with=("optional",)),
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
