from django import template
from apps.acl.utils import is_permitted
from django.contrib.auth import get_user_model

User = get_user_model()
register = template.Library()


@register.filter
def story_attachments_for(story, user):
    return story.visible_attachments_for(user)


@register.filter
def story_tags_for(story, user):
    return story.relevant_tags_for(user)


@register.simple_tag
def can(user, action, obj):
    """Check if a user can perform an action on an object.
    Usage: {% can request.user 'change' meeting %}
    """
    return is_permitted(user, action, obj)


@register.filter
def get_item(dictionary, key):
    """Get an item from a dictionary by key.
    Usage: {{ story_attachments|get_item:key }}
    """
    if not dictionary:
        return None
    
    return dictionary.get(key)


@register.simple_tag
def get_stories_for(story_attachments, element_type, element_id):
    """Get stories for a specific element.
    Usage: {% get_stories_for story_attachments 'socialrole' socialrole.id as stories %}
    """
    if not story_attachments:
        return []
    
    key = f'{element_type}_{element_id}'
    return story_attachments.get(key, [])


@register.filter
def youtube_embed(url):
    """Convert YouTube URL to embed format.
    Handles:
    - https://www.youtube.com/watch?v=VIDEO_ID
    - https://youtu.be/VIDEO_ID
    - https://www.youtube.com/embed/VIDEO_ID (already embed format)
    """
    import re
    
    if not url:
        return url
    
    # Already in embed format
    if '/embed/' in url:
        return url
    
    # Extract video ID from watch?v= format
    watch_match = re.search(r'[?&]v=([^&]+)', url)
    if watch_match:
        video_id = watch_match.group(1)
        return f'https://www.youtube.com/embed/{video_id}'
    
    # Extract video ID from youtu.be format
    short_match = re.search(r'youtu\.be/([^?&]+)', url)
    if short_match:
        video_id = short_match.group(1)
        return f'https://www.youtube.com/embed/{video_id}'
    
    # Return original URL if no match (might be Vimeo or other)
    return url


@register.filter
def get_pending_users_count(user):
    """Get count of pending user registrations for approvers and superusers.
    Usage: {{ request.user|get_pending_users_count }}
    """
    if not user.is_authenticated:
        return 0

    if not (user.is_superuser or user.can_approve_people()):
        return 0

    pending_qs = User.objects.filter(is_approved=False, is_active=False)
    if user.is_superuser or user.is_admin():
        return pending_qs.count()
    return pending_qs.filter(invited_by=user).count()


@register.filter
def get_pending_commons_count(user):
    """Count of pending commons invites received plus pending applications awaiting the user's review.
    Usage: {{ request.user|get_pending_commons_count }}
    """
    if not user.is_authenticated:
        return 0

    from apps.commons.models import CommonsApplication, CommonsInvite
    from apps.commons.utils import get_user_commons_queryset

    invite_count = CommonsInvite.objects.filter(
        invited_user=user, status=CommonsInvite.STATUS_PENDING
    ).count()

    my_commons = get_user_commons_queryset(user)
    application_count = CommonsApplication.objects.filter(
        commons__in=my_commons, status=CommonsApplication.STATUS_PENDING
    ).count()

    return invite_count + application_count
