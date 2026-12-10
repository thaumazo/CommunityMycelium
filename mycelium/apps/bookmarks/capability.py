from apps.core.capabilities import Capability, CapabilityIntegration


CAPABILITY = Capability(
    id="bookmarks",
    apps=("apps.bookmarks",),
    platform_apps=("apps.users", "apps.acl"),
    integrates_with=(
        CapabilityIntegration(
            target="users",
            description="People can favourite visible objects and find them in their favourites.",
            current_state="Favourites and orientation progress are retained when inactive.",
        ),
        CapabilityIntegration(
            target="stories",
            description="People can favourite Stories when both Capabilities are active.",
            current_state="Favourites are retained when either Capability is inactive.",
        ),
        CapabilityIntegration(
            target="coordination",
            description="People can favourite Moves and see them first in the Move list.",
            current_state="Favourite controls and sorting are hidden when Bookmarks is inactive.",
        ),
    ),
)
