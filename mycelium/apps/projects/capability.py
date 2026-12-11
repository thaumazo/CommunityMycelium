from apps.core.capabilities import Capability, CapabilityIntegration


CAPABILITY = Capability(
    id="moves",
    apps=("apps.projects",),
    platform_apps=("apps.users", "apps.acl", "apps.utils"),
    integrates_with=(
        CapabilityIntegration(
            target="coordination",
            description="Moves belong to the broader Coordination grouping alongside Tasks and Meetings.",
            current_state="Tasks and Meetings remain available independently of the Moves switch.",
        ),
        CapabilityIntegration(
            target="bioregions",
            description="Moves can be associated with Bioregions and displayed on their maps.",
            current_state="Move models and migrations reference Bioregions; connections are hidden when either Capability is inactive.",
        ),
        CapabilityIntegration(
            target="locations",
            description="Moves can be associated with Locations.",
            current_state="Move models and migrations reference Locations; map markers require both Capabilities.",
        ),
        CapabilityIntegration(
            target="capitals",
            description="Moves can record Capitals used and produced.",
            current_state="Move-Capital links require both Capabilities to be active and are retained when either is inactive.",
        ),
        CapabilityIntegration(
            target="stories",
            description="Stories can connect to Moves and Move-Capital relationships.",
            current_state="Connections and community notes are retained while either Capability is inactive.",
        ),
        CapabilityIntegration(
            target="bookmarks",
            description="Moves can be bookmarked.",
            current_state="Move bookmarks are retained while either Capability is inactive.",
        ),
        CapabilityIntegration(
            target="relationships",
            description="Moves can be parties to Relationship proposals.",
            current_state="Existing Move proposals remain visible but cannot be acted on while Moves is inactive.",
        ),
    ),
)
