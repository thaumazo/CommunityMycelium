from django.urls import path
from apps.core.activation import locations_required
from .views import (
    location_list_view,
    location_create_view,
    location_detail_view,
    location_edit_view,
    location_delete_view,
    location_geocode_lookup_view,
)

urlpatterns = [
    path("", locations_required(location_list_view), name="location_list"),
    path("create/", locations_required(location_create_view), name="location_create"),
    path("geocode/", locations_required(location_geocode_lookup_view), name="location_geocode_lookup"),
    path("<int:pk>/", locations_required(location_detail_view), name="location_detail"),
    path("<int:pk>/edit/", locations_required(location_edit_view), name="location_edit"),
    path("<int:pk>/delete/", locations_required(location_delete_view), name="location_delete"),
]
