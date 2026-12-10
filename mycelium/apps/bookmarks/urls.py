from django.urls import path
from apps.core.activation import bookmarks_required

from . import views

urlpatterns = [
    path('', bookmarks_required(views.bookmark_list_view), name='bookmark_list'),
    path('toggle/<str:app_label>/<str:model>/<int:object_pk>/', bookmarks_required(views.bookmark_toggle_view), name='bookmark_toggle'),
]
