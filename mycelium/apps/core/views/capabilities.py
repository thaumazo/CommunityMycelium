from django.apps import apps
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpResponseBadRequest
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST, require_safe

from apps.core.activation import MANAGED_CAPABILITIES, is_capability_active
from apps.core.capabilities import CapabilityError, check_installed_apps, resolve_capabilities
from apps.core.capability_catalog import CAPABILITIES
from apps.core.models import CapabilityState


@staff_member_required
@require_safe
def capability_list(request):
    resolve_capabilities(CAPABILITIES, [capability.id for capability in CAPABILITIES])
    by_id = {capability.id: capability for capability in CAPABILITIES}
    capabilities = []
    for capability in CAPABILITIES:
        capabilities.append({
            "capability": capability,
            "managed": capability.id in MANAGED_CAPABILITIES,
            "active": is_capability_active(capability.id) if capability.id in MANAGED_CAPABILITIES else None,
            "apps": [
                {"name": name, "installed": apps.is_installed(name)}
                for name in capability.apps
            ],
            "platform_apps": [
                {"name": name, "installed": apps.is_installed(name)}
                for name in capability.platform_apps
            ],
            "integrations": [
                {"details": integration, "catalogued": integration.target in by_id}
                for integration in capability.integrates_with
            ],
            "required_by": [
                other.id for other in CAPABILITIES if capability.id in other.requires
            ],
            "integrated_by": [
                {"source": other.id, "source_name": other.display_name, "details": integration}
                for other in CAPABILITIES
                for integration in other.integrates_with
                if integration.target == capability.id
            ],
        })
    return render(request, "core/capabilities.html", {"capabilities": capabilities})


@staff_member_required
@require_POST
def capability_activation(request, capability_id):
    if not request.user.is_superuser:
        raise PermissionDenied
    if capability_id not in MANAGED_CAPABILITIES or not any(c.id == capability_id for c in CAPABILITIES):
        raise Http404("Activation is not available for this Capability.")
    action = request.POST.get("action")
    if action not in ("activate", "deactivate"):
        return HttpResponseBadRequest("Invalid activation action.")
    if action == "activate":
        try:
            required = resolve_capabilities(CAPABILITIES, [capability_id])
            check_installed_apps(required, apps.is_installed)
            if any(c.id != capability_id for c in required):
                raise CapabilityError("Required Capability activation is not yet supported.")
        except CapabilityError as exc:
            messages.error(request, str(exc))
            return redirect("core:capability_list")
    elif any(capability_id in c.requires for c in CAPABILITIES):
        messages.error(request, f"A catalogued Capability requires {capability_id.capitalize()}; deactivation is not supported.")
        return redirect("core:capability_list")
    CapabilityState.objects.update_or_create(
        capability_id=capability_id, defaults={"active": action == "activate"}
    )
    messages.success(request, f"{capability_id.replace('_', ' ').title()} {'activated' if action == 'activate' else 'deactivated'}.")
    return redirect("core:capability_list")
