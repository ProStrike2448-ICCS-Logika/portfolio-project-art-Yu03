from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Avg, Count, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views import View
from django.views.generic import CreateView, DetailView, ListView, UpdateView

from notifications.models import Notification

from .forms import CommentForm, GroupForm, PostForm, ReviewForm
from .models import Comment, Group, GroupMembership, Like, Post, PostMedia, Review, Share

Role = GroupMembership.Role
Kind = Notification.Kind


def is_group_admin(user, group):
    if user == group.owner or user.is_site_admin:
        return True
    return GroupMembership.objects.filter(group=group, user=user, role=Role.ADMIN, is_banned=False).exists()


def is_group_staff(user, group):
    if is_group_admin(user, group):
        return True
    return GroupMembership.objects.filter(group=group, user=user, role=Role.MODERATOR, is_banned=False).exists()


def can_moderate_post(user, post):
    """Автор, адмін сайту або (для поста в групі) модератор/адмін групи."""
    if user == post.author or user.is_site_admin:
        return True
    return bool(post.group and is_group_staff(user, post.group))


# ───────────── Публікації ─────────────

class PostCreateView(LoginRequiredMixin, CreateView):
    """Пост у профілі або (якщо в URL є group_id) у групі."""

    form_class = PostForm
    template_name = "social/post_form.html"

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        group_id = kwargs.get("group_id")
        self.group = get_object_or_404(Group, pk=group_id) if group_id else None
        if self.group and not GroupMembership.objects.filter(
            group=self.group, user=request.user, is_banned=False
        ).exists():
            messages.error(request, "Публікувати в групі можуть лише її учасники.")
            return redirect("social:group_detail", pk=self.group.pk)
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["group"] = self.group
        return context

    def form_valid(self, form):
        post = form.save(commit=False)
        post.author = self.request.user
        post.group = self.group
        post.save()
        file = form.cleaned_data.get("media")
        if file:
            kind = "video" if file.content_type.startswith("video/") else "photo"
            PostMedia.objects.create(post=post, file=file, kind=kind)
        self.object = post
        messages.success(self.request, "Публікацію створено.")
        return redirect("social:post_detail", pk=post.pk)


class PostDetailView(DetailView):
    template_name = "social/post_detail.html"
    context_object_name = "post"
    queryset = Post.objects.select_related("author", "group").prefetch_related("media")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        post = self.object
        user = self.request.user

        liked = user_review = None
        can_delete = False
        if user.is_authenticated:
            liked = post.likes.filter(user=user).exists()
            user_review = post.reviews.filter(author=user).first()
            can_delete = can_moderate_post(user, post)

        context.update(
            comments=post.comments.filter(parent=None).select_related("author").prefetch_related("replies__author"),
            comment_form=CommentForm(),
            likes_count=post.likes.count(),
            shares_count=post.shares.count(),
            liked=liked,
            can_delete=can_delete,
            review_form=ReviewForm(instance=user_review),
            reviews=post.reviews.select_related("author"),
            avg_rating=post.reviews.aggregate(avg=Avg("rating"))["avg"],
        )
        return context


class PostDeleteView(LoginRequiredMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        post = get_object_or_404(Post, pk=pk)
        if not can_moderate_post(request.user, post):
            raise PermissionDenied
        group = post.group
        post.delete()
        messages.info(request, "Публікацію видалено.")
        if group:
            return redirect("social:group_detail", pk=group.pk)
        return redirect("home:index")


class PostLikeView(LoginRequiredMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        post = get_object_or_404(Post, pk=pk)
        like, created = Like.objects.get_or_create(user=request.user, post=post)
        if created:
            if post.author != request.user:
                Notification.objects.create(recipient=post.author, actor=request.user, kind=Kind.LIKE, target=post)
        else:
            like.delete()
        if request.headers.get("x-requested-with") == "XMLHttpRequest":
            return JsonResponse({"liked": created, "count": post.likes.count()})
        return redirect("social:post_detail", pk=pk)


class CommentAddView(LoginRequiredMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        post = get_object_or_404(Post, pk=pk)
        form = CommentForm(request.POST)
        if form.is_valid():
            comment = form.save(commit=False)
            comment.post = post
            comment.author = request.user
            parent_id = request.POST.get("parent", "")
            if parent_id.isdigit():
                parent = get_object_or_404(Comment, pk=int(parent_id), post=post)
                comment.parent = parent.parent or parent  # лише два рівні
            comment.save()
            if post.author != request.user:
                Notification.objects.create(
                    recipient=post.author, actor=request.user, kind=Kind.COMMENT, target=post
                )
        else:
            messages.error(request, "Коментар не може бути порожнім.")
        return redirect("social:post_detail", pk=pk)


class CommentDeleteView(LoginRequiredMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        comment = get_object_or_404(Comment.objects.select_related("post"), pk=pk)
        if request.user != comment.author and not can_moderate_post(request.user, comment.post):
            raise PermissionDenied
        post_pk = comment.post_id
        comment.delete()
        return redirect("social:post_detail", pk=post_pk)


class PostShareView(LoginRequiredMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        post = get_object_or_404(Post, pk=pk)
        Share.objects.create(user=request.user, post=post, comment=request.POST.get("comment", "")[:300])
        if post.author != request.user:
            Notification.objects.create(recipient=post.author, actor=request.user, kind=Kind.SHARE, target=post)
        messages.success(request, "Публікацією поділилися.")
        return redirect("social:post_detail", pk=pk)


# ───────────── Групи ─────────────

class GroupListView(ListView):
    template_name = "social/group_list.html"
    context_object_name = "groups"
    paginate_by = 12

    def get_template_names(self):
        # AJAX-запит («Показати більше») отримує лише картки груп, без всієї сторінки
        if self.request.headers.get("x-requested-with") == "XMLHttpRequest":
            return ["social/_group_items.html"]
        return super().get_template_names()

    def render_to_response(self, context, **kwargs):
        response = super().render_to_response(context, **kwargs)
        response["X-Has-Next"] = "1" if context["page_obj"].has_next() else "0"
        return response

    def get_queryset(self):
        groups = Group.objects.annotate(
            members_count=Count("memberships", filter=Q(memberships__is_banned=False), distinct=True),
            avg_rating=Avg("reviews__rating"),
        ).order_by("-members_count", "name")
        q = self.request.GET.get("q", "").strip()
        if q:
            groups = groups.filter(Q(name__icontains=q) | Q(description__icontains=q))
        return groups

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["q"] = self.request.GET.get("q", "")
        context["my_group_ids"] = set()
        if self.request.user.is_authenticated:
            context["my_group_ids"] = set(
                GroupMembership.objects.filter(user=self.request.user, is_banned=False).values_list(
                    "group_id", flat=True
                )
            )
        return context


class GroupDetailView(DetailView):
    model = Group
    template_name = "social/group_detail.html"
    context_object_name = "group"

    def get_template_names(self):
        # AJAX-запит («Показати більше») отримує лише картки постів, без всієї сторінки
        if self.request.headers.get("x-requested-with") == "XMLHttpRequest":
            return ["home/_feed_items.html"]
        return super().get_template_names()

    def render_to_response(self, context, **kwargs):
        response = super().render_to_response(context, **kwargs)
        response["X-Has-Next"] = "1" if context["posts"].has_next() else "0"
        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        group = self.object
        user = self.request.user

        posts = (
            group.posts.select_related("author", "group")
            .prefetch_related("media")
            .annotate(likes_count=Count("likes", distinct=True), comments_count=Count("comments", distinct=True))
        )
        page = Paginator(posts, 10).get_page(self.request.GET.get("page"))

        membership = user_review = None
        liked_ids = set()
        if user.is_authenticated:
            membership = GroupMembership.objects.filter(group=group, user=user).first()
            user_review = group.reviews.filter(author=user).first()
            liked_ids = set(
                Like.objects.filter(user=user, post_id__in=[p.id for p in page]).values_list("post_id", flat=True)
            )

        context.update(
            posts=page,
            liked_ids=liked_ids,
            membership=membership,
            is_member=bool(membership and not membership.is_banned),
            is_banned=bool(membership and membership.is_banned),
            is_admin=user.is_authenticated and is_group_admin(user, group),
            is_staff=user.is_authenticated and is_group_staff(user, group),
            members_count=group.memberships.filter(is_banned=False).count(),
            review_form=ReviewForm(instance=user_review),
            reviews=group.reviews.select_related("author"),
            avg_rating=group.reviews.aggregate(avg=Avg("rating"))["avg"],
        )
        return context


class GroupCreateView(LoginRequiredMixin, CreateView):
    form_class = GroupForm
    template_name = "social/group_form.html"

    def form_valid(self, form):
        group = form.save(commit=False)
        group.owner = self.request.user
        group.save()
        GroupMembership.objects.create(group=group, user=self.request.user, role=Role.ADMIN)
        self.object = group
        messages.success(self.request, "Групу створено.")
        return redirect("social:group_detail", pk=group.pk)


class GroupUpdateView(LoginRequiredMixin, UpdateView):
    model = Group
    form_class = GroupForm
    template_name = "social/group_form.html"

    def get_object(self, queryset=None):
        group = super().get_object(queryset)
        if not is_group_admin(self.request.user, group):
            raise PermissionDenied
        return group

    def get_success_url(self):
        return reverse("social:group_detail", args=[self.object.pk])


class GroupDeleteView(LoginRequiredMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        group = get_object_or_404(Group, pk=pk)
        if request.user != group.owner and not request.user.is_site_admin:
            raise PermissionDenied
        group.delete()
        messages.info(request, "Групу видалено.")
        return redirect("social:group_list")


class GroupJoinView(LoginRequiredMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        group = get_object_or_404(Group, pk=pk)
        membership, created = GroupMembership.objects.get_or_create(group=group, user=request.user)
        if membership.is_banned:
            messages.error(request, "Вас заблоковано в цій групі.")
        elif created:
            Notification.objects.create(recipient=group.owner, actor=request.user, kind=Kind.GROUP, target=group)
            messages.success(request, f"Ви приєдналися до «{group.name}».")
        return redirect("social:group_detail", pk=pk)


class GroupLeaveView(LoginRequiredMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        group = get_object_or_404(Group, pk=pk)
        if request.user == group.owner:
            messages.error(request, "Власник не може покинути групу.")
        else:
            GroupMembership.objects.filter(group=group, user=request.user).delete()
        return redirect("social:group_detail", pk=pk)


class GroupMembersView(DetailView):
    model = Group
    template_name = "social/group_members.html"
    context_object_name = "group"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        group = self.object
        user = self.request.user
        context["memberships"] = group.memberships.select_related("user").order_by("joined_at")
        context["is_staff"] = user.is_authenticated and is_group_staff(user, group)
        context["is_admin"] = user.is_authenticated and is_group_admin(user, group)
        return context


class MemberActionView(LoginRequiredMixin, View):
    """POST action = kick | ban | unban | promote | demote."""

    http_method_names = ["post"]

    def post(self, request, group_pk, user_pk):
        group = get_object_or_404(Group, pk=group_pk)
        if not is_group_staff(request.user, group):
            raise PermissionDenied

        target = get_object_or_404(GroupMembership, group=group, user_id=user_pk)
        action = request.POST.get("action")

        if target.user_id == group.owner_id or target.user == request.user:
            messages.error(request, "Цю дію не можна виконати над цим учасником.")
            return redirect("social:group_members", pk=group_pk)

        # модератор керує лише звичайними учасниками й не змінює ролі
        if not is_group_admin(request.user, group) and (
            target.role != Role.MEMBER or action in ("promote", "demote")
        ):
            raise PermissionDenied

        if action == "kick":
            target.delete()
        elif action == "ban":
            target.is_banned = True
            target.save()
        elif action == "unban":
            target.is_banned = False
            target.save()
        elif action == "promote":
            target.role = Role.MODERATOR if target.role == Role.MEMBER else Role.ADMIN
            target.save()
        elif action == "demote":
            target.role = Role.MODERATOR if target.role == Role.ADMIN else Role.MEMBER
            target.save()
        return redirect("social:group_members", pk=group_pk)


# ───────────── Відгуки ─────────────

class ReviewPostView(LoginRequiredMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        post = get_object_or_404(Post, pk=pk)
        form = ReviewForm(request.POST)
        if post.author == request.user:
            messages.error(request, "Не можна оцінювати власну публікацію.")
        elif form.is_valid():
            Review.objects.update_or_create(author=request.user, post=post, defaults=form.cleaned_data)
            messages.success(request, "Відгук збережено.")
        else:
            messages.error(request, "Оберіть оцінку від 1 до 5.")
        return redirect("social:post_detail", pk=pk)


class ReviewGroupView(LoginRequiredMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        group = get_object_or_404(Group, pk=pk)
        form = ReviewForm(request.POST)
        if group.owner == request.user:
            messages.error(request, "Не можна оцінювати власну групу.")
        elif form.is_valid():
            Review.objects.update_or_create(author=request.user, group=group, defaults=form.cleaned_data)
            messages.success(request, "Відгук збережено.")
        else:
            messages.error(request, "Оберіть оцінку від 1 до 5.")
        return redirect("social:group_detail", pk=pk)


class ReviewDeleteView(LoginRequiredMixin, View):
    """Видалити відгук може автор або адміністратор сайту (модерація)."""

    http_method_names = ["post"]

    def post(self, request, pk):
        review = get_object_or_404(Review, pk=pk)
        if request.user != review.author and not request.user.is_site_admin:
            raise PermissionDenied
        post_id, group_id = review.post_id, review.group_id
        review.delete()
        if post_id:
            return redirect("social:post_detail", pk=post_id)
        return redirect("social:group_detail", pk=group_id)