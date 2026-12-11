from apps.core.capabilities import Capability, CapabilityIntegration


CAPABILITY = Capability(
    id="stories",
    apps=("apps.stories",),
    platform_apps=("apps.users", "apps.acl", "apps.utils"),
    integrates_with=(
        CapabilityIntegration(
            target="social_roles",
            description="Stories can connect to a person's Social Role.",
            current_state="The relationship and its Story attachments are retained when Stories is inactive.",
        ),
        CapabilityIntegration(
            target="pitfalls",
            description="Stories can connect to a person's Pitfall.",
            current_state="The relationship and its Story attachments are retained when Stories is inactive.",
        ),
        CapabilityIntegration(
            target="moves",
            description="Moves can display Stories and community notes, and import capital-related Stories.",
            current_state="Move connections are hidden when Stories or Moves is inactive; existing data is retained.",
        ),
        CapabilityIntegration(
            target="users",
            description="Stories can connect to people and their character relationships.",
            current_state="Connections and permissions are retained when Stories is inactive.",
        ),
    ),
)
