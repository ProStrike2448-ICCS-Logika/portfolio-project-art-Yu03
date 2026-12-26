import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.urls import reverse

from notifications.models import Notification

from .forms import PostForm, ReviewForm
from .models import Comment, Group, GroupMembership, Like, Post, PostMedia, Review, Share

User = get_user_model()
PASSWORD = "StrongPass123!"
Role = GroupMembership.Role

TEMP_MEDIA = tempfile.mkdtemp()


def make_user(username, **kwargs):
    return User.objects.create_user(username=username, email=f"{username}@example.com", password=PASSWORD, **kwargs)


def make_group(owner, name="Python"):
    group = Group.objects.create(name=name, owner=owner)
    GroupMembership.objects.create(group=group, user=owner, role=Role.ADMIN)
    return group


def add_member(group, user, role=Role.MEMBER, banned=False):
    return GroupMembership.objects.create(group=group, user=user, role=role, is_banned=banned)


@override_settings(MEDIA_ROOT=TEMP_MEDIA)
class SocialTestCase(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEMP_MEDIA, ignore_errors=True)

    def setUp(self):
        self.author = make_user("author")
        self.other = make_user("other")
        self.client.force_login(self.author)


class PostTests(SocialTestCase):
    def test_create_text_post_in_profile(self):
        response = self.client.post(reverse("social:post_create"), {"text": "Привіт, світе"})
        post = Post.objects.get()
        self.assertRedirects(response, reverse("social:post_detail", args=[post.pk]))
        self.assertEqual((post.author, post.group, post.text), (self.author, None, "Привіт, світе"))

    def test_empty_post_is_rejected(self):
        response = self.client.post(reverse("social:post_create"), {})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Post.objects.count(), 0)

    def test_post_with_photo_creates_media(self):
        photo = SimpleUploadedFile("pic.png", b"fake-png", content_type="image/png")
        self.client.post(reverse("social:post_create"), {"text": "", "media": photo})
        self.assertEqual(PostMedia.objects.get().kind, "photo")

    def test_post_with_video_creates_media(self):
        video = SimpleUploadedFile("clip.mp4", b"fake-mp4", content_type="video/mp4")
        self.client.post(reverse("social:post_create"), {"media": video})
        self.assertEqual(PostMedia.objects.get().kind, "video")

    def test_non_media_file_is_rejected(self):
        pdf = SimpleUploadedFile("doc.pdf", b"%PDF", content_type="application/pdf")
        response = self.client.post(reverse("social:post_create"), {"text": "x", "media": pdf})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Post.objects.count(), 0)

    def test_create_requires_login(self):
        self.client.logout()
        response = self.client.post(reverse("social:post_create"), {"text": "x"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Post.objects.count(), 0)

    def test_post_detail_is_public(self):
        post = Post.objects.create(author=self.author, text="Відкритий пост")
        self.client.logout()
        self.assertContains(self.client.get(reverse("social:post_detail", args=[post.pk])), "Відкритий пост")

    def test_author_can_delete_post(self):
        post = Post.objects.create(author=self.author, text="x")
        self.client.post(reverse("social:post_delete", args=[post.pk]))
        self.assertEqual(Post.objects.count(), 0)

    def test_stranger_cannot_delete_post(self):
        post = Post.objects.create(author=self.author, text="x")
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(reverse("social:post_delete", args=[post.pk])).status_code, 403)
        self.assertEqual(Post.objects.count(), 1)

    def test_delete_is_post_only(self):
        post = Post.objects.create(author=self.author, text="x")
        self.assertEqual(self.client.get(reverse("social:post_delete", args=[post.pk])).status_code, 405)

    def test_site_admin_can_delete_any_post(self):
        post = Post.objects.create(author=self.other, text="x")
        self.client.force_login(make_user("boss", role="admin"))
        self.client.post(reverse("social:post_delete", args=[post.pk]))
        self.assertEqual(Post.objects.count(), 0)

    def test_post_form_validation(self):
        self.assertFalse(PostForm({}).is_valid())
        self.assertTrue(PostForm({"text": "ok"}).is_valid())
        self.assertTrue(PostForm({"link": "https://example.com"}).is_valid())


class GroupPostTests(SocialTestCase):
    def setUp(self):
        super().setUp()
        self.group = make_group(self.other)
        self.url = reverse("social:post_create_in_group", args=[self.group.pk])

    def test_non_member_cannot_post_in_group(self):
        response = self.client.post(self.url, {"text": "x"})
        self.assertRedirects(response, reverse("social:group_detail", args=[self.group.pk]))
        self.assertEqual(Post.objects.count(), 0)

    def test_member_can_post_in_group(self):
        add_member(self.group, self.author)
        self.client.post(self.url, {"text": "Привіт, група"})
        self.assertEqual(Post.objects.get().group, self.group)

    def test_banned_member_cannot_post(self):
        add_member(self.group, self.author, banned=True)
        self.client.post(self.url, {"text": "x"})
        self.assertEqual(Post.objects.count(), 0)

    def test_group_staff_can_delete_members_post(self):
        add_member(self.group, self.author)
        post = Post.objects.create(author=self.author, group=self.group, text="x")
        self.client.force_login(self.other)  # власник групи = адмін
        self.client.post(reverse("social:post_delete", args=[post.pk]))
        self.assertEqual(Post.objects.count(), 0)

    def test_plain_member_cannot_delete_others_post(self):
        add_member(self.group, self.author)
        post = Post.objects.create(author=self.other, group=self.group, text="x")
        self.assertEqual(self.client.post(reverse("social:post_delete", args=[post.pk])).status_code, 403)


class LikeTests(SocialTestCase):
    def setUp(self):
        super().setUp()
        self.post = Post.objects.create(author=self.other, text="x")
        self.url = reverse("social:post_like", args=[self.post.pk])

    def test_like_then_unlike(self):
        self.client.post(self.url)
        self.assertEqual(Like.objects.filter(user=self.author, post=self.post).count(), 1)
        self.client.post(self.url)
        self.assertEqual(Like.objects.count(), 0)

    def test_like_notifies_author(self):
        self.client.post(self.url)
        n = Notification.objects.get()
        self.assertEqual((n.recipient, n.actor, n.kind, n.target), (self.other, self.author, Notification.Kind.LIKE, self.post))

    def test_like_own_post_does_not_notify(self):
        mine = Post.objects.create(author=self.author, text="x")
        self.client.post(reverse("social:post_like", args=[mine.pk]))
        self.assertEqual(Notification.objects.count(), 0)

    def test_ajax_like_returns_json(self):
        response = self.client.post(self.url, HTTP_X_REQUESTED_WITH="XMLHttpRequest")
        self.assertEqual(response.json(), {"liked": True, "count": 1})

    def test_like_requires_login(self):
        self.client.logout()
        self.client.post(self.url)
        self.assertEqual(Like.objects.count(), 0)

    def test_db_forbids_double_like(self):
        Like.objects.create(user=self.author, post=self.post)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Like.objects.create(user=self.author, post=self.post)


class CommentTests(SocialTestCase):
    def setUp(self):
        super().setUp()
        self.post = Post.objects.create(author=self.other, text="x")
        self.add_url = reverse("social:comment_add", args=[self.post.pk])

    def test_add_comment_notifies_post_author(self):
        self.client.post(self.add_url, {"text": "Класно!"})
        comment = Comment.objects.get()
        self.assertEqual((comment.author, comment.post, comment.parent), (self.author, self.post, None))
        self.assertEqual(Notification.objects.get().kind, Notification.Kind.COMMENT)

    def test_empty_comment_is_rejected(self):
        self.client.post(self.add_url, {"text": ""})
        self.assertEqual(Comment.objects.count(), 0)

    def test_reply_to_reply_is_attached_to_top_level_comment(self):
        top = Comment.objects.create(post=self.post, author=self.other, text="top")
        reply = Comment.objects.create(post=self.post, author=self.other, text="reply", parent=top)
        self.client.post(self.add_url, {"text": "deep", "parent": reply.pk})
        self.assertEqual(Comment.objects.get(text="deep").parent, top)

    def test_parent_from_another_post_is_404(self):
        other_post = Post.objects.create(author=self.other, text="y")
        foreign = Comment.objects.create(post=other_post, author=self.other, text="z")
        response = self.client.post(self.add_url, {"text": "x", "parent": foreign.pk})
        self.assertEqual(response.status_code, 404)

    def test_comment_author_can_delete(self):
        c = Comment.objects.create(post=self.post, author=self.author, text="mine")
        self.client.post(reverse("social:comment_delete", args=[c.pk]))
        self.assertEqual(Comment.objects.count(), 0)

    def test_post_author_can_delete_comment_under_own_post(self):
        c = Comment.objects.create(post=self.post, author=self.author, text="x")
        self.client.force_login(self.other)
        self.client.post(reverse("social:comment_delete", args=[c.pk]))
        self.assertEqual(Comment.objects.count(), 0)

    def test_stranger_cannot_delete_comment(self):
        c = Comment.objects.create(post=self.post, author=self.other, text="x")
        response = self.client.post(reverse("social:comment_delete", args=[c.pk]))
        self.assertEqual(response.status_code, 403)
        self.assertEqual(Comment.objects.count(), 1)


class ShareTests(SocialTestCase):
    def test_share_creates_record_and_notifies(self):
        post = Post.objects.create(author=self.other, text="x")
        self.client.post(reverse("social:post_share", args=[post.pk]), {"comment": "Раджу"})
        self.assertEqual(Share.objects.get().comment, "Раджу")
        self.assertEqual(Notification.objects.get().kind, Notification.Kind.SHARE)


class GroupTests(SocialTestCase):
    def test_create_group_makes_owner_admin(self):
        response = self.client.post(reverse("social:group_create"), {"name": "Django", "description": "Про Django"})
        group = Group.objects.get()
        self.assertRedirects(response, reverse("social:group_detail", args=[group.pk]))
        self.assertEqual(group.owner, self.author)
        self.assertEqual(GroupMembership.objects.get().role, Role.ADMIN)

    def test_group_name_must_be_unique(self):
        make_group(self.other, name="Django")
        response = self.client.post(reverse("social:group_create"), {"name": "Django"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Group.objects.count(), 1)

    def test_join_creates_membership_and_notifies_owner(self):
        group = make_group(self.other)
        self.client.post(reverse("social:group_join", args=[group.pk]))
        self.client.post(reverse("social:group_join", args=[group.pk]))  # повторно — без дубля
        self.assertEqual(GroupMembership.objects.filter(group=group, user=self.author).count(), 1)
        self.assertEqual(Notification.objects.filter(recipient=self.other, kind=Notification.Kind.GROUP).count(), 1)

    def test_banned_user_stays_banned_after_join_attempt(self):
        group = make_group(self.other)
        add_member(group, self.author, banned=True)
        self.client.post(reverse("social:group_join", args=[group.pk]))
        self.assertTrue(GroupMembership.objects.get(group=group, user=self.author).is_banned)

    def test_leave_group(self):
        group = make_group(self.other)
        add_member(group, self.author)
        self.client.post(reverse("social:group_leave", args=[group.pk]))
        self.assertFalse(GroupMembership.objects.filter(group=group, user=self.author).exists())

    def test_owner_cannot_leave_own_group(self):
        group = make_group(self.author)
        self.client.post(reverse("social:group_leave", args=[group.pk]))
        self.assertTrue(GroupMembership.objects.filter(group=group, user=self.author).exists())

    def test_only_group_admin_can_edit(self):
        group = make_group(self.other)
        add_member(group, self.author)
        self.assertEqual(self.client.get(reverse("social:group_edit", args=[group.pk])).status_code, 403)
        self.client.force_login(self.other)
        response = self.client.post(reverse("social:group_edit", args=[group.pk]), {"name": "Нова назва", "description": ""})
        self.assertEqual(response.status_code, 302)
        group.refresh_from_db()
        self.assertEqual(group.name, "Нова назва")

    def test_only_owner_can_delete_group(self):
        group = make_group(self.other)
        self.assertEqual(self.client.post(reverse("social:group_delete", args=[group.pk])).status_code, 403)
        self.client.force_login(self.other)
        self.client.post(reverse("social:group_delete", args=[group.pk]))
        self.assertEqual(Group.objects.count(), 0)

    def test_group_list_search(self):
        make_group(self.other, name="Python")
        make_group(self.other, name="Кулінарія")
        response = self.client.get(reverse("social:group_list"), {"q": "pyth"})
        self.assertEqual([g.name for g in response.context["groups"]], ["Python"])

    def test_group_list_show_more_returns_fragment_and_header(self):
        for i in range(13):  # на сторінці 12
            make_group(self.other, name=f"Група {i}")
        ajax = {"HTTP_X_REQUESTED_WITH": "XMLHttpRequest"}
        first = self.client.get(reverse("social:group_list"), **ajax)
        self.assertEqual(first["X-Has-Next"], "1")
        self.assertNotContains(first, "<html")
        second = self.client.get(reverse("social:group_list"), {"page": 2}, **ajax)
        self.assertEqual(second["X-Has-Next"], "0")


class MemberActionTests(SocialTestCase):
    def setUp(self):
        super().setUp()
        self.owner = make_user("owner")
        self.group = make_group(self.owner)
        self.mod = make_user("mod")
        add_member(self.group, self.mod, role=Role.MODERATOR)
        self.member = make_user("member")
        add_member(self.group, self.member)
        self.client.force_login(self.mod)

    def act(self, user, action):
        return self.client.post(reverse("social:member_action", args=[self.group.pk, user.pk]), {"action": action})

    def role_of(self, user):
        return GroupMembership.objects.get(group=self.group, user=user).role

    def test_moderator_can_ban_and_unban_member(self):
        self.act(self.member, "ban")
        self.assertTrue(GroupMembership.objects.get(user=self.member).is_banned)
        self.act(self.member, "unban")
        self.assertFalse(GroupMembership.objects.get(user=self.member).is_banned)

    def test_moderator_can_kick_member(self):
        self.act(self.member, "kick")
        self.assertFalse(GroupMembership.objects.filter(user=self.member).exists())

    def test_moderator_cannot_change_roles(self):
        self.assertEqual(self.act(self.member, "promote").status_code, 403)
        self.assertEqual(self.role_of(self.member), Role.MEMBER)

    def test_moderator_cannot_touch_other_moderator(self):
        other_mod = make_user("mod2")
        add_member(self.group, other_mod, role=Role.MODERATOR)
        self.assertEqual(self.act(other_mod, "kick").status_code, 403)

    def test_nobody_can_touch_the_owner(self):
        self.client.force_login(self.owner)
        self.act(self.owner, "kick")
        self.assertTrue(GroupMembership.objects.filter(user=self.owner).exists())
        self.client.force_login(self.mod)
        self.act(self.owner, "ban")
        self.assertFalse(GroupMembership.objects.get(user=self.owner).is_banned)

    def test_admin_promotes_and_demotes(self):
        self.client.force_login(self.owner)
        self.act(self.member, "promote")
        self.assertEqual(self.role_of(self.member), Role.MODERATOR)
        self.act(self.member, "promote")
        self.assertEqual(self.role_of(self.member), Role.ADMIN)
        self.act(self.member, "demote")
        self.assertEqual(self.role_of(self.member), Role.MODERATOR)

    def test_regular_member_cannot_manage(self):
        self.client.force_login(self.member)
        self.assertEqual(self.act(self.mod, "kick").status_code, 403)

    def test_unknown_member_is_404(self):
        stranger = make_user("stranger")
        self.assertEqual(self.act(stranger, "kick").status_code, 404)

    def test_members_page_opens(self):
        self.assertEqual(self.client.get(reverse("social:group_members", args=[self.group.pk])).status_code, 200)


class ReviewTests(SocialTestCase):
    def setUp(self):
        super().setUp()
        self.post = Post.objects.create(author=self.other, text="x")
        self.url = reverse("social:review_post", args=[self.post.pk])

    def test_review_post(self):
        self.client.post(self.url, {"rating": 5, "text": "Супер"})
        review = Review.objects.get()
        self.assertEqual((review.author, review.post, review.rating), (self.author, self.post, 5))

    def test_second_review_updates_instead_of_duplicating(self):
        self.client.post(self.url, {"rating": 5, "text": "Супер"})
        self.client.post(self.url, {"rating": 2, "text": "Передумав"})
        self.assertEqual(Review.objects.count(), 1)
        self.assertEqual(Review.objects.get().rating, 2)

    def test_cannot_review_own_post(self):
        mine = Post.objects.create(author=self.author, text="x")
        self.client.post(reverse("social:review_post", args=[mine.pk]), {"rating": 5})
        self.assertEqual(Review.objects.count(), 0)

    def test_rating_must_be_1_to_5(self):
        for bad in (0, 6, "abc", ""):
            self.client.post(self.url, {"rating": bad})
        self.assertEqual(Review.objects.count(), 0)
        self.assertFalse(ReviewForm({"rating": 6}).is_valid())

    def test_review_group(self):
        group = make_group(self.other)
        self.client.post(reverse("social:review_group", args=[group.pk]), {"rating": 4, "text": "Ок"})
        self.assertEqual(Review.objects.get().group, group)

    def test_cannot_review_own_group(self):
        group = make_group(self.author)
        self.client.post(reverse("social:review_group", args=[group.pk]), {"rating": 4})
        self.assertEqual(Review.objects.count(), 0)

    def test_author_can_delete_review(self):
        review = Review.objects.create(author=self.author, post=self.post, rating=3)
        self.client.post(reverse("social:review_delete", args=[review.pk]))
        self.assertEqual(Review.objects.count(), 0)

    def test_stranger_cannot_delete_review(self):
        review = Review.objects.create(author=self.other, post=self.post, rating=3)
        self.assertEqual(self.client.post(reverse("social:review_delete", args=[review.pk])).status_code, 403)

    def test_site_admin_moderates_reviews(self):
        review = Review.objects.create(author=self.other, post=self.post, rating=1, text="Образа")
        self.client.force_login(make_user("boss", role="admin"))
        self.client.post(reverse("social:review_delete", args=[review.pk]))
        self.assertEqual(Review.objects.count(), 0)

    def test_db_requires_exactly_one_target(self):
        group = make_group(self.other)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Review.objects.create(author=self.author, rating=3) 
        with self.assertRaises(IntegrityError), transaction.atomic():
            Review.objects.create(author=self.author, post=self.post, group=group, rating=3)  # одразу обидва