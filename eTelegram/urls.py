from django.urls import path

from . import views

app_name = "eTelegram"

urlpatterns = [
    path("", views.IndexView.as_view(), name="index"),
]