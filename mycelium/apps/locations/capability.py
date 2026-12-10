from apps.core.capabilities import Capability, CapabilityIntegration


CAPABILITY = Capability(
    id="locations",
    apps=("apps.locations",),
    platform_apps=("apps.users", "apps.acl", "apps.utils"),
    integrates_with=(
        CapabilityIntegration(
            target="bioregions",
            description="Locations can belong to Bioregions and appear on their maps.",
            current_state="Currently coupled: Location models and migrations reference Bioregions. The integration requires both Capabilities to be active.",
        ),
        CapabilityIntegration(
            target="coordination",
            description="Moves can be associated with Locations.",
            current_state="Currently coupled: Move models and migrations reference Locations.",
        ),
        CapabilityIntegration(
            target="stories",
            description="Stories can be associated with Locations and shown on maps.",
            current_state="Currently coupled: Story models and migrations reference Locations.",
        ),
        CapabilityIntegration(
            target="communities",
            description="Communities can be associated with Locations.",
            current_state="Currently coupled: Community models and migrations reference Locations.",
        ),
        CapabilityIntegration(
            target="capitals",
            description="Locations can be associated with Capitals.",
            current_state="Currently coupled: Location relationship models and migrations reference Capitals. The integration requires both Capabilities to be active.",
        ),
    ),
)
