from dataclasses import dataclass
from typing import Callable, Iterable


@dataclass(frozen=True)
class CapabilityIntegration:
    target: str
    description: str
    current_state: str

    @property
    def target_name(self):
        return self.target.replace("_", " ").title()


@dataclass(frozen=True)
class Capability:
    id: str
    apps: tuple[str, ...]
    requires: tuple[str, ...] = ()
    platform_apps: tuple[str, ...] = ()
    integrates_with: tuple[CapabilityIntegration, ...] = ()

    @property
    def display_name(self):
        return self.id.replace("_", " ").title()


class CapabilityError(ValueError):
    pass


def resolve_capabilities(
    catalog: Iterable[Capability], requested: Iterable[str]
) -> list[Capability]:
    by_id = {}
    app_owners = {}
    for capability in catalog:
        if not capability.id or capability.id in by_id:
            raise CapabilityError(f"Duplicate or empty Capability ID: {capability.id!r}")
        by_id[capability.id] = capability
        for app in capability.apps:
            if app in app_owners:
                raise CapabilityError(
                    f"Django app {app!r} belongs to both "
                    f"{app_owners[app]!r} and {capability.id!r}."
                )
            app_owners[app] = capability.id

    ordered = []
    visiting = set()
    visited = set()

    def visit(capability_id):
        if capability_id in visited:
            return
        if capability_id in visiting:
            raise CapabilityError(f"Capability dependency cycle involving {capability_id!r}.")
        if capability_id not in by_id:
            raise CapabilityError(f"Unknown required or requested Capability: {capability_id!r}.")
        visiting.add(capability_id)
        capability = by_id[capability_id]
        for dependency in capability.requires:
            visit(dependency)
        visiting.remove(capability_id)
        visited.add(capability_id)
        ordered.append(capability)

    for capability_id in requested:
        visit(capability_id)
    return ordered


def check_installed_apps(
    capabilities: Iterable[Capability], is_installed: Callable[[str], bool]
) -> None:
    for capability in capabilities:
        for app in (*capability.apps, *capability.platform_apps):
            if not is_installed(app):
                raise CapabilityError(
                    f"Capability {capability.id!r} requires installed Django app {app!r}."
                )
