from apps.core.capabilities import Capability, CapabilityIntegration


CAPABILITY = Capability(
    id="social_roles",
    apps=("apps.socialroles",),
    platform_apps=("apps.users", "apps.acl", "apps.utils"),
    integrates_with=(
        CapabilityIntegration(
            target="users",
            description="People can select Social Roles in orientation and on their profiles.",
            current_state="Selections, character relationships and permissions are retained when inactive.",
        ),
        CapabilityIntegration(
            target="stories",
            description="Stories can connect to a person's individual Social Role.",
            current_state="The integration requires both Capabilities to be active; attachments are retained.",
        ),
    ),
)
