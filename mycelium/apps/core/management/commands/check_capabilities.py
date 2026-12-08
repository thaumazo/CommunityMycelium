from django.apps import apps
from django.core.management.base import BaseCommand, CommandError

from apps.core.capabilities import CapabilityError, check_installed_apps, resolve_capabilities
from apps.core.capability_catalog import CAPABILITIES


class Command(BaseCommand):
    help = "Check declared Capability dependencies and required Django apps."

    def add_arguments(self, parser):
        parser.add_argument("capabilities", nargs="*", help="Capability IDs (default: all catalogued).")

    def handle(self, *args, **options):
        requested = options["capabilities"] or [capability.id for capability in CAPABILITIES]
        try:
            resolved = resolve_capabilities(CAPABILITIES, requested)
            check_installed_apps(resolved, apps.is_installed)
        except CapabilityError as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(
            "Declared requirements checked (partial catalog): "
            + ", ".join(capability.id for capability in resolved)
        )
