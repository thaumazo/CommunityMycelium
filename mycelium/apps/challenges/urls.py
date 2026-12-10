from django.urls import path
from apps.core.activation import challenges_required
from .views import (
    challenge_list_view,
    challenge_create_view,
    challenge_detail_view,
    challenge_edit_view,
    challenge_delete_view,
)

urlpatterns = [
    path("", challenges_required(challenge_list_view), name="challenge_list"),
    path("create/", challenges_required(challenge_create_view), name="challenge_create"),
    path("<int:pk>/", challenges_required(challenge_detail_view), name="challenge_detail"),
    path("<int:pk>/edit/", challenges_required(challenge_edit_view), name="challenge_edit"),
    path("<int:pk>/delete/", challenges_required(challenge_delete_view), name="challenge_delete"),
]
