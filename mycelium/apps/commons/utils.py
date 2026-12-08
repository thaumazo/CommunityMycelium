from django.db.models import Q
from .models import Commons


def get_visible_commons_queryset(user):
    """Commons a user is permitted to view, for use in querysets/pickers."""
    if not user or not user.is_authenticated:
        return Commons.objects.filter(view_public=True)
    if user.is_superuser:
        return Commons.objects.all()
    return Commons.objects.filter(
        Q(created_by=user) | Q(owners=user) | Q(admins=user) | Q(members=user)
        | Q(view_members=True) | Q(view_public=True)
    ).distinct()


def get_user_commons_queryset(user):
    """Commons a user belongs to (owner/admin/member) - used to populate visible_to_commons pickers."""
    if not user or not user.is_authenticated:
        return Commons.objects.none()
    if user.is_superuser:
        return Commons.objects.all()
    return Commons.objects.filter(
        Q(owners=user) | Q(admins=user) | Q(members=user)
    ).distinct()


def get_selectable_commons_queryset(user, instance=None):
    """Include the user's commons and any already shared with the instance."""
    commons = get_user_commons_queryset(user)
    if instance is not None and instance.pk:
        commons = commons.distinct() | instance.visible_to_commons.distinct()
    return commons.distinct().order_by("title")
