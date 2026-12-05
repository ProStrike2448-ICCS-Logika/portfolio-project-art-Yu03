from django.urls import path

from . import views

app_name = "social"

urlpatterns = [
    path("posts/new/", views.PostCreateView.as_view(), name="post_create"),
    path("groups/<int:group_id>/posts/new/", views.PostCreateView.as_view(), name="post_create_in_group"),
    path("posts/<int:pk>/", views.PostDetailView.as_view(), name="post_detail"),
    path("posts/<int:pk>/delete/", views.PostDeleteView.as_view(), name="post_delete"),
    path("posts/<int:pk>/like/", views.PostLikeView.as_view(), name="post_like"),
    path("posts/<int:pk>/comment/", views.CommentAddView.as_view(), name="comment_add"),
    path("posts/<int:pk>/share/", views.PostShareView.as_view(), name="post_share"),
    path("posts/<int:pk>/review/", views.ReviewPostView.as_view(), name="review_post"),
    path("comments/<int:pk>/delete/", views.CommentDeleteView.as_view(), name="comment_delete"),

    path("groups/", views.GroupListView.as_view(), name="group_list"),
    path("groups/new/", views.GroupCreateView.as_view(), name="group_create"),
    path("groups/<int:pk>/", views.GroupDetailView.as_view(), name="group_detail"),
    path("groups/<int:pk>/edit/", views.GroupUpdateView.as_view(), name="group_edit"),
    path("groups/<int:pk>/delete/", views.GroupDeleteView.as_view(), name="group_delete"),
    path("groups/<int:pk>/join/", views.GroupJoinView.as_view(), name="group_join"),
    path("groups/<int:pk>/leave/", views.GroupLeaveView.as_view(), name="group_leave"),
    path("groups/<int:pk>/members/", views.GroupMembersView.as_view(), name="group_members"),
    path("groups/<int:group_pk>/members/<int:user_pk>/", views.MemberActionView.as_view(), name="member_action"),
    path("groups/<int:pk>/review/", views.ReviewGroupView.as_view(), name="review_group"),

    path("reviews/<int:pk>/delete/", views.ReviewDeleteView.as_view(), name="review_delete"),
]