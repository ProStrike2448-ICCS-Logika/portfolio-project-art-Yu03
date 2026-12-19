from django.urls import path

from . import views

app_name = "chat"

urlpatterns = [
    path("", views.ChatListView.as_view(), name="list"),
    path("new-group/", views.GroupChatCreateView.as_view(), name="group_create"),
    path("with/<str:username>/", views.StartPrivateChatView.as_view(), name="start_private"),
    path("<int:pk>/", views.ChatDetailView.as_view(), name="detail"),
    path("<int:pk>/leave/", views.LeaveChatView.as_view(), name="leave"),
    path("api/messages/", views.MessageListAPI.as_view(), name="api_messages"),
    path("api/messages/<int:pk>/", views.MessageDetailAPI.as_view(), name="api_message_detail"),
]