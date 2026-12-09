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


def is_capitals_target(app_label, model_name):
    return (app_label, model_name) in CAPITAL_TARGETS


def without_capitals_targets(queryset):
    return queryset.exclude(
        Q(content_type__app_label="capitals", content_type__model="capital")
        | Q(content_type__app_label="projects", content_type__model__in=("projectcapitalin", "projectcapitalout"))
        | Q(content_type__app_label="locations", content_type__model="locationcapital")
    )


def is_capitals_active():
    active = CapabilityState.objects.filter(capability_id="capitals").values_list("active", flat=True).first()
    return active if active is not None else True


def capitals_required(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not is_capitals_active():
            raise Http404("Capitals is inactive.")
        return view(request, *args, **kwargs)

    return wrapped


def capability_context(request):
    return {"capitals_active": is_capitals_active()}
