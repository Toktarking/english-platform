from django.urls import path
from . import views

urlpatterns = [
    path("config/", views.configuration),
    path("subscribe/", views.subscribe),
    path("unsubscribe/", views.unsubscribe),
]
