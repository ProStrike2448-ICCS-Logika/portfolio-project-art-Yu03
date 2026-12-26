from django.contrib.auth import views as auth_views
from django.urls import path

from . import views



urlpatterns = [
    path("register/", views.RegisterView.as_view(), name="register"),
    path("login/", auth_views.LoginView.as_view(template_name="users/login.html"), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("profile/edit/", views.ProfileEditView.as_view(), name="profile_edit"),
    path("people/", views.UserListView.as_view(), name="user_list"),
    path("friends/", views.FriendsView.as_view(), name="friends"),
    path("friends/request/<str:username>/", views.FriendRequestView.as_view(), name="friend_request"),
    path("friends/accept/<int:pk>/", views.FriendAcceptView.as_view(), name="friend_accept"),
    path("friends/delete/<int:pk>/", views.FriendDeleteView.as_view(), name="friend_delete"),
    path("follow/<str:username>/", views.FollowView.as_view(), name="follow"),
    path("unfollow/<str:username>/", views.UnfollowView.as_view(), name="unfollow"),
    path("u/<str:username>/", views.ProfileView.as_view(), name="profile"),
]