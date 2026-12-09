from django.urls import path
from apps.core.activation import capitals_required
from .views import (
    capital_list_view,
    capital_create_view,
    capital_detail_view,
    capital_edit_view,
    capital_delete_view,
)

urlpatterns = [
    path("", capitals_required(capital_list_view), name="capital_list"),
    path("create/", capitals_required(capital_create_view), name="capital_create"),
    path("<int:pk>/", capitals_required(capital_detail_view), name="capital_detail"),
    path("<int:pk>/edit/", capitals_required(capital_edit_view), name="capital_edit"),
    path("<int:pk>/delete/", capitals_required(capital_delete_view), name="capital_delete"),
]
