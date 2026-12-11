from apps.core.capabilities import Capability, CapabilityIntegration


CAPABILITY = Capability(
    id="capitals",
    apps=("apps.capitals",),
    platform_apps=("apps.users", "apps.acl", "apps.utils"),
    integrates_with=(
        CapabilityIntegration(
            target="moves",
            description="Moves can record Capitals used and produced.",
            current_state="Currently coupled: Move relationship models and migrations require Capitals. The integration is hidden while Capitals is inactive.",
        ),
        CapabilityIntegration(
            target="locations",
            description="Locations can be associated with Capitals.",
            current_state="Currently coupled: Location relationship models and migrations require Capitals. The integration requires both Capabilities to be active.",
        ),
        CapabilityIntegration(
            target="stories",
            description="Stories can attach to Capitals and Move-Capital relationships.",
            current_state="Currently coupled: Story code imports Capitals and Move-Capital models. Move-Capital connections require both Capitals and Moves to be active.",
        ),
    ),
)
