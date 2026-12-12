from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views import View
from django.views.generic import CreateView, DetailView, ListView, TemplateView, UpdateView

from notifications.models import Notification
from social.models import Like, Post

from .forms import ProfileForm, RegisterForm
from .models import Follow, Friendship, User


class RegisterView(CreateView):
    form_class = RegisterForm
    template_name = "users/register.html"

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect("home:index")
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        self.object = form.save()
        login(self.request, self.object)
        messages.success(self.request, "Ласкаво просимо до ETelegram!")
        return redirect("home:index")


class ProfileView(DetailView):
    model = User
    slug_field = "username"
    slug_url_kwarg = "username"
    template_name = "users/profile.html"
    context_object_name = "profile_user"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        profile_user = self.object
        me = self.request.user

        posts = (
            Post.objects.filter(author=profile_user, group__isnull=True)
            .select_related("author", "group")
            .prefetch_related("media")
            .annotate(
                likes_count=Count("likes", distinct=True),
                comments_count=Count("comments", distinct=True),
            )
        )
        page = Paginator(posts, 10).get_page(self.request.GET.get("page"))

        friendship = None
        is_following = False
        liked_ids = set()
        if me.is_authenticated:
            friendship = Friendship.objects.filter(
                Q(from_user=me, to_user=profile_user) | Q(from_user=profile_user, to_user=me)
            ).first()
            is_following = Follow.objects.filter(follower=me, following=profile_user).exists()
            liked_ids = set(
                Like.objects.filter(user=me, post_id__in=[p.id for p in page]).values_list("post_id", flat=True)
            )

        context.update(
            posts=page,
            liked_ids=liked_ids,
            friendship=friendship,  # None / pending (від кого — friendship.from_user) / accepted
            is_following=is_following,
            friends_count=Friendship.objects.filter(
                Q(from_user=profile_user) | Q(to_user=profile_user), status=Friendship.Status.ACCEPTED
            ).count(),
            followers_count=profile_user.followers.count(),
            following_count=profile_user.following.count(),
        )
        return context


class ProfileEditView(LoginRequiredMixin, UpdateView):
    form_class = ProfileForm
    template_name = "users/profile_edit.html"

    def get_object(self, queryset=None):
        return self.request.user

    def get_success_url(self):
        return reverse("profile", args=[self.request.user.username])

    def form_valid(self, form):
        messages.success(self.request, "Профіль оновлено.")
        return super().form_valid(form)


class UserListView(ListView):
    template_name = "users/user_list.html"
    context_object_name = "people"
    paginate_by = 20

    def get_template_names(self):
        if self.request.headers.get("x-requested-with") == "XMLHttpRequest":
            return ["users/_user_items.html"]
        return super().get_template_names()

    def render_to_response(self, context, **kwargs):
        response = super().render_to_response(context, **kwargs)
        response["X-Has-Next"] = "1" if context["page_obj"].has_next() else "0"
        return response

    def get_queryset(self):
        people = User.objects.filter(is_active=True).order_by("username")
        if self.request.user.is_authenticated:
            people = people.exclude(pk=self.request.user.pk)
        q = self.request.GET.get("q", "").strip()
        if q:
            people = people.filter(
                Q(username__icontains=q) | Q(first_name__icontains=q) | Q(last_name__icontains=q)
            )
        return people

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["q"] = self.request.GET.get("q", "")
        return context



class FriendsView(LoginRequiredMixin, TemplateView):
    template_name = "users/friends.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        me = self.request.user
        accepted = Friendship.objects.filter(
            Q(from_user=me) | Q(to_user=me), status=Friendship.Status.ACCEPTED
        ).select_related("from_user", "to_user")
        # (запис дружби, інша людина) — запис потрібен для кнопки «видалити з друзів»
        context["friends"] = [(f, f.to_user if f.from_user == me else f.from_user) for f in accepted]
        context["incoming"] = Friendship.objects.filter(
            to_user=me, status=Friendship.Status.PENDING
        ).select_related("from_user")
        context["outgoing"] = Friendship.objects.filter(
            from_user=me, status=Friendship.Status.PENDING
        ).select_related("to_user")
        return context


class FriendRequestView(LoginRequiredMixin, View):
    http_method_names = ["post"]

    def post(self, request, username):
        other = get_object_or_404(User, username=username)
        if other == request.user:
            messages.error(request, "Не можна додати в друзі самого себе.")
        elif Friendship.objects.filter(
            Q(from_user=request.user, to_user=other) | Q(from_user=other, to_user=request.user)
        ).exists():
            messages.info(request, "Запит уже існує або ви вже друзі.")
        else:
            fr = Friendship.objects.create(from_user=request.user, to_user=other)
            Notification.objects.create(
                recipient=other, actor=request.user, kind=Notification.Kind.FRIEND_REQUEST, target=fr
            )
            messages.success(request, "Запит у друзі надіслано.")
        return redirect("profile", username=username)


class FriendAcceptView(LoginRequiredMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        fr = get_object_or_404(Friendship, pk=pk, to_user=request.user, status=Friendship.Status.PENDING)
        fr.status = Friendship.Status.ACCEPTED
        fr.save()
        Notification.objects.create(
            recipient=fr.from_user, actor=request.user, kind=Notification.Kind.FRIEND_ACCEPTED
        )
        messages.success(request, f"Тепер ви друзі з {fr.from_user.username}.")
        return redirect("friends")


class FriendDeleteView(LoginRequiredMixin, View):

    http_method_names = ["post"]

    def post(self, request, pk):
        fr = get_object_or_404(Friendship, Q(from_user=request.user) | Q(to_user=request.user), pk=pk)
        fr.delete()
        messages.info(request, "Готово.")
        return redirect("friends")



class FollowView(LoginRequiredMixin, View):
    http_method_names = ["post"]

    def post(self, request, username):
        other = get_object_or_404(User, username=username)
        if other != request.user:
            _, created = Follow.objects.get_or_create(follower=request.user, following=other)
            if created:
                Notification.objects.create(recipient=other, actor=request.user, kind=Notification.Kind.FOLLOW)
        return redirect("profile", username=username)


class UnfollowView(LoginRequiredMixin, View):
    http_method_names = ["post"]

    def post(self, request, username):
        other = get_object_or_404(User, username=username)
        Follow.objects.filter(follower=request.user, following=other).delete()
        return redirect("profile", username=username)