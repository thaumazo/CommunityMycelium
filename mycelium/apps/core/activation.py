from functools import wraps

from django.db.models import Q
from django.http import Http404

from apps.core.models import CapabilityState


CAPITAL_TARGETS = {
    ("capitals", "capital"),
    ("projects", "projectcapitalin"),
    ("projects", "projectcapitalout"),
    ("locations", "locationcapital"),
}
LOCATION_TARGETS = {
    ("locations", "location"),
    ("locations", "locationcapital"),
}
BIOREGION_TARGETS = {("bioregions", "bioregion")}
CHALLENGE_TARGETS = {("challenges", "challenge")}
FACET_TARGETS = {
    ("metacrisis_facets", "metacrisis_facet"),
    ("metacrisis_facets", "usermetacrisisfacet"),
}
STORY_TARGETS = {("stories", "story")}
SOCIAL_ROLE_TARGETS = {("socialroles", "socialrole"), ("socialroles", "usersocialrole")}
PITFALL_TARGETS = {("maladaptives", "maladaptive"), ("maladaptives", "usermaladaptive")}
MOVE_TARGETS = {
    ("projects", "project"),
    ("projects", "projectcapitalin"),
    ("projects", "projectcapitalout"),
}
MANAGED_CAPABILITIES = frozenset({"capitals", "locations", "bioregions", "challenges", "metacrisis_facets", "stories", "social_roles", "pitfalls", "bookmarks", "moves"})


def is_capability_active(capability_id):
    if capability_id not in MANAGED_CAPABILITIES:
        raise ValueError(f"Activation is not managed for {capability_id!r}.")
    active = CapabilityState.objects.filter(capability_id=capability_id).values_list("active", flat=True).first()
    return active if active is not None else True


def is_capitals_active():
    return is_capability_active("capitals")


def is_locations_active():
    return is_capability_active("locations")


def is_bioregions_active():
    return is_capability_active("bioregions")


def is_challenges_active():
    return is_capability_active("challenges")


def is_metacrisis_facets_active():
    return is_capability_active("metacrisis_facets")


def is_stories_active():
    return is_capability_active("stories")


def is_social_roles_active():
    return is_capability_active("social_roles")


def is_pitfalls_active():
    return is_capability_active("pitfalls")


def is_bookmarks_active():
    return is_capability_active("bookmarks")


def is_moves_active():
    return is_capability_active("moves")


def managed_capability_states():
    stored = dict(
        CapabilityState.objects.filter(capability_id__in=MANAGED_CAPABILITIES)
        .values_list("capability_id", "active")
    )
    return {capability_id: stored.get(capability_id, True) for capability_id in MANAGED_CAPABILITIES}


def inactive_targets():
    states = managed_capability_states()
    targets = set()
    if not states["capitals"]:
        targets.update(CAPITAL_TARGETS)
    if not states["locations"]:
        targets.update(LOCATION_TARGETS)
    if not states["bioregions"]:
        targets.update(BIOREGION_TARGETS)
    if not states["challenges"]:
        targets.update(CHALLENGE_TARGETS)
    if not states["metacrisis_facets"]:
        targets.update(FACET_TARGETS)
    if not states["stories"]:
        targets.update(STORY_TARGETS)
    if not states["social_roles"]:
        targets.update(SOCIAL_ROLE_TARGETS)
    if not states["pitfalls"]:
        targets.update(PITFALL_TARGETS)
    if not states["moves"]:
        targets.update(MOVE_TARGETS)
    return targets


def without_inactive_targets(queryset, targets):
    if not targets:
        return queryset
    condition = Q()
    for app_label, model_name in targets:
        condition |= Q(content_type__app_label=app_label, content_type__model=model_name)
    return queryset.exclude(condition)


def capability_required(capability_id):
    def decorator(view):
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            if not is_capability_active(capability_id):
                raise Http404(f"{capability_id.capitalize()} is inactive.")
            return view(request, *args, **kwargs)

        return wrapped
    return decorator


capitals_required = capability_required("capitals")
locations_required = capability_required("locations")
bioregions_required = capability_required("bioregions")
challenges_required = capability_required("challenges")
metacrisis_facets_required = capability_required("metacrisis_facets")
stories_required = capability_required("stories")
social_roles_required = capability_required("social_roles")
pitfalls_required = capability_required("pitfalls")
bookmarks_required = capability_required("bookmarks")
moves_required = capability_required("moves")


def capability_context(request):
    states = managed_capability_states()
    return {
        "capitals_active": states["capitals"],
        "locations_active": states["locations"],
        "bioregions_active": states["bioregions"],
        "challenges_active": states["challenges"],
        "metacrisis_facets_active": states["metacrisis_facets"],
        "stories_active": states["stories"],
        "social_roles_active": states["social_roles"],
        "pitfalls_active": states["pitfalls"],
        "bookmarks_active": states["bookmarks"],
        "moves_active": states["moves"],
    }
