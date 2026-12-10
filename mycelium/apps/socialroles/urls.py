from django.urls import path
from apps.core.activation import social_roles_required
from .views import (
    socialrole_list_view,
    socialrole_create_view,
    socialrole_detail_view,
    socialrole_edit_view,
    socialrole_delete_view,
)

urlpatterns = [
    path("", social_roles_required(socialrole_list_view), name="socialrole_list"),
    path("create/", social_roles_required(socialrole_create_view), name="socialrole_create"),
    path("<int:pk>/", social_roles_required(socialrole_detail_view), name="socialrole_detail"),
    path("<int:pk>/edit/", social_roles_required(socialrole_edit_view), name="socialrole_edit"),
    path("<int:pk>/delete/", social_roles_required(socialrole_delete_view), name="socialrole_delete"),
]
