from apps.core.capabilities import Capability


CAPABILITY = Capability(
    id="capitals",
    apps=("apps.capitals",),
    platform_apps=("apps.users", "apps.acl", "apps.utils"),
    integrates_with=("coordination", "locations", "stories"),
)
