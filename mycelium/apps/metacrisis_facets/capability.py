from apps.core.capabilities import Capability, CapabilityIntegration


CAPABILITY = Capability(
    id="metacrisis_facets",
    apps=("apps.metacrisis_facets",),
    platform_apps=("apps.users", "apps.acl", "apps.utils"),
    integrates_with=(
        CapabilityIntegration(
            target="users",
            description="People can select Facets during orientation and on their profiles.",
            current_state="Selections and character relationships are retained when inactive.",
        ),
        CapabilityIntegration(
            target="stories",
            description="Stories can reference Facets; existing character relationship attachments are preserved.",
            current_state="Existing attachments are retained when inactive.",
        ),
    ),
)
