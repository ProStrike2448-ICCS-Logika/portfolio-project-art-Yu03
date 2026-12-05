from datetime import timedelta

from django.db.models import Count, Q
from django.utils import timezone
from django.views.generic import ListView

from social.models import Group, GroupMembership, Like, Post
from custom_auth.models import Follow, Friendship, User


class IndexView(ListView):

    template_name = "home/home.html"
    context_object_name = "posts"
    paginate_by = 10

    def get_queryset(self):
        posts = (
            Post.objects.select_related("author", "group")
            .prefetch_related("media")
            .annotate(likes_count=Count("likes", distinct=True), comments_count=Count("comments", distinct=True))
        )
        me = self.request.user
        if not me.is_authenticated:
            return posts.filter(group__isnull=True)

        # автори, чиї пости показуємо: я, мої друзі і ті, на кого я підписаний
        author_ids = {me.id}
        for f in Friendship.objects.filter(Q(from_user=me) | Q(to_user=me), status=Friendship.Status.ACCEPTED):
            author_ids.update((f.from_user_id, f.to_user_id))
        author_ids.update(Follow.objects.filter(follower=me).values_list("following_id", flat=True))
        group_ids = GroupMembership.objects.filter(user=me, is_banned=False).values_list("group_id", flat=True)

        return posts.filter(Q(author_id__in=author_ids, group__isnull=True) | Q(group_id__in=group_ids))

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        me = self.request.user

        context["liked_ids"] = set()
        people = User.objects.filter(is_active=True)
        if me.is_authenticated:
            context["liked_ids"] = set(
                Like.objects.filter(user=me, post_id__in=[p.id for p in context["posts"]]).values_list(
                    "post_id", flat=True
                )
            )
            people = people.exclude(pk=me.pk)

        context["popular_users"] = people.annotate(followers_count=Count("followers", distinct=True)).order_by(
            "-followers_count", "-date_joined"
        )[:5]
        context["popular_groups"] = Group.objects.annotate(
            members_count=Count("memberships", distinct=True)
        ).order_by("-members_count", "-created_at")[:5]
        context["trending_posts"] = (
            Post.objects.filter(created_at__gte=timezone.now() - timedelta(days=7))
            .select_related("author")
            .annotate(likes_count=Count("likes", distinct=True))
            .order_by("-likes_count", "-created_at")[:5]
        )
        return context