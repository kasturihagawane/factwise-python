from django.urls import path

from api import views

urlpatterns = [
    path("", views.api_root),  # same homepage under /api/
    # Users
    path("users/", views.users),
    path("users/<str:pk>/", views.user_detail),
    path("users/<str:pk>/teams/", views.user_teams),
    # Teams
    path("teams/", views.teams),
    path("teams/<str:pk>/", views.team_detail),
    path("teams/<str:pk>/users/", views.team_users),
    path("teams/<str:pk>/boards/", views.team_boards),
    # Boards and tasks
    path("boards/", views.boards),
    path("boards/<str:pk>/close/", views.board_close),
    path("boards/<str:pk>/tasks/", views.board_tasks),
    path("boards/<str:pk>/export/", views.board_export),
    path("tasks/<str:pk>/status/", views.task_status),
]
