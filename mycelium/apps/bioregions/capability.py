from apps.core.capabilities import Capability, CapabilityIntegration


CAPABILITY = Capability(
    id="bioregions",
    apps=("apps.bioregions",),
    platform_apps=("apps.users", "apps.acl", "apps.utils"),
    integrates_with=(
        CapabilityIntegration(
            target="locations",
            description="Locations can belong to Bioregions and appear on their maps.",
            current_state="Currently coupled: Location models and migrations reference Bioregions. The integration requires both Capabilities to be active.",
        ),
        CapabilityIntegration(
            target="commons",
            description="Commons can be associated with Bioregions and share their visibility.",
            current_state="Currently coupled: Commons and Bioregion models and migrations reference each other.",
        ),
        CapabilityIntegration(
            target="coordination",
            description="Moves can be associated with Bioregions.",
            current_state="Currently coupled: Move models and migrations reference Bioregions.",
        ),
        CapabilityIntegration(
            target="communities",
            description="Communities can be associated with Bioregions.",
            current_state="Currently coupled: Community models and migrations reference Bioregions.",
        ),
        CapabilityIntegration(
            target="challenges",
            description="Challenges can be associated with Bioregions.",
            current_state="Currently coupled: Challenge models, migrations and visibility rules reference Bioregions. The integration requires both Capabilities to be active.",
        ),
        CapabilityIntegration(
            target="stories",
            description="Stories can be attached to Bioregions.",
            current_state="Story attachments use generic references to Bioregions.",
        ),
    ),
)
