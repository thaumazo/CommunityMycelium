from django.urls import path
from apps.core.activation import pitfalls_required
from .views import (
    maladaptive_list_view,
    maladaptive_create_view,
    maladaptive_detail_view,
    maladaptive_edit_view,
    maladaptive_delete_view,
)

urlpatterns = [
    path("", pitfalls_required(maladaptive_list_view), name="maladaptive_list"),
    path("create/", pitfalls_required(maladaptive_create_view), name="maladaptive_create"),
    path("<int:pk>/", pitfalls_required(maladaptive_detail_view), name="maladaptive_detail"),
    path("<int:pk>/edit/", pitfalls_required(maladaptive_edit_view), name="maladaptive_edit"),
    path("<int:pk>/delete/", pitfalls_required(maladaptive_delete_view), name="maladaptive_delete"),
]
