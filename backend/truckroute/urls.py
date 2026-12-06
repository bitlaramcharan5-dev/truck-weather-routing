from django.urls import path

from planner import views

urlpatterns = [
    path("api/geocode", views.geocode_view),
    path("api/plan", views.plan_view),
    path("api/health", views.health_view),
]
