from django.urls import path
from apps.core.activation import bioregions_required, challenges_required
from .views import (
    bioregion_list_view,
    bioregion_create_view,
    bioregion_detail_view,
    bioregion_edit_view,
    bioregion_delete_view,
    bioregion_challenge_import_view,
    bioregion_tile_proxy_view,
)

urlpatterns = [
    path("", bioregions_required(bioregion_list_view), name="bioregion_list"),
    path("create/", bioregions_required(bioregion_create_view), name="bioregion_create"),
    path("<int:pk>/", bioregions_required(bioregion_detail_view), name="bioregion_detail"),
    path("tiles/<str:provider>/<int:z>/<int:x>/<int:y>/", bioregions_required(bioregion_tile_proxy_view), name="bioregion_tile_proxy"),
    path("tiles/<str:provider>/<int:z>/<int:x>/<int:y>.png", bioregions_required(bioregion_tile_proxy_view)),
    path("<int:pk>/import-challenges/", bioregions_required(challenges_required(bioregion_challenge_import_view)), name="bioregion_challenge_import"),
    path("<int:pk>/edit/", bioregions_required(bioregion_edit_view), name="bioregion_edit"),
    path("<int:pk>/delete/", bioregions_required(bioregion_delete_view), name="bioregion_delete"),
]
