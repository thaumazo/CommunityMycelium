from apps.core.capabilities import Capability, CapabilityIntegration


CAPABILITY = Capability(
    id="challenges",
    apps=("apps.challenges",),
    platform_apps=("apps.users", "apps.acl", "apps.utils"),
    integrates_with=(
        CapabilityIntegration(
            target="bioregions",
            description="Challenges can be associated with Bioregions and imported from their pages.",
            current_state="Currently coupled: Challenge models, migrations and visibility rules reference Bioregions. The integration requires both Capabilities to be active.",
        ),
        CapabilityIntegration(
            target="metacrisis_facets",
            description="Challenges can be associated with Metacrisis Facets.",
            current_state="Challenge models and migrations reference Metacrisis Facets. The integration requires both Capabilities to be active.",
        ),
        CapabilityIntegration(
            target="stories",
            description="Stories can be attached to Challenges.",
            current_state="Story attachments use generic references to Challenges.",
        ),
    ),
)
