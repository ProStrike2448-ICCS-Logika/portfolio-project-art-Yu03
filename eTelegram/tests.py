from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from chat.models import Chat, ChatMember
from social.models import Group, GroupMembership, Like, Post

User = get_user_model()
users_app = User._meta.app_config
Friendship = users_app.get_model("Friendship")
Follow = users_app.get_model("Follow")

PASSWORD = "StrongPass123!"
AJAX = {"HTTP_X_REQUESTED_WITH": "XMLHttpRequest"}


def make_user(username, **kwargs):
    return User.objects.create_user(username=username, email=f"{username}@example.com", password=PASSWORD, **kwargs)


def feed_texts(response):
    return [p.text for p in response.context["posts"]]


class FeedTests(TestCase):
    def setUp(self):
        self.me = make_user("me")
        self.friend = make_user("friend")
        self.followed = make_user("followed")
        self.stranger = make_user("stranger")
        Friendship.objects.create(from_user=self.friend, to_user=self.me, status=Friendship.Status.ACCEPTED)
        Follow.objects.create(follower=self.me, following=self.followed)

        for user in (self.me, self.friend, self.followed, self.stranger):
            Post.objects.create(author=user, text=f"post of {user.username}")

        self.my_group = Group.objects.create(name="Моя", owner=self.stranger)
        GroupMembership.objects.create(group=self.my_group, user=self.stranger, role=GroupMembership.Role.ADMIN)
        GroupMembership.objects.create(group=self.my_group, user=self.me)
        self.foreign_group = Group.objects.create(name="Чужа", owner=self.stranger)
        Post.objects.create(author=self.stranger, group=self.my_group, text="in my group")
        Post.objects.create(author=self.friend, group=self.foreign_group, text="friend in foreign group")

    def test_anonymous_sees_only_profile_posts(self):
        texts = feed_texts(self.client.get("/"))
        self.assertEqual(len(texts), 4)
        self.assertNotIn("in my group", texts)

    def test_logged_in_feed_contains_me_friends_following_and_my_groups(self):
        self.client.force_login(self.me)
        texts = feed_texts(self.client.get("/"))
        self.assertCountEqual(
            texts, ["post of me", "post of friend", "post of followed", "in my group"]
        )

    def test_feed_hides_strangers_and_groups_i_am_not_in(self):
        self.client.force_login(self.me)
        texts = feed_texts(self.client.get("/"))
        self.assertNotIn("post of stranger", texts)
        self.assertNotIn("friend in foreign group", texts)

    def test_pending_request_does_not_open_feed(self):
        Friendship.objects.filter(from_user=self.friend).update(status=Friendship.Status.PENDING)
        self.client.force_login(self.me)
        self.assertNotIn("post of friend", feed_texts(self.client.get("/")))

    def test_banned_group_member_does_not_see_group_posts(self):
        GroupMembership.objects.filter(group=self.my_group, user=self.me).update(is_banned=True)
        self.client.force_login(self.me)
        self.assertNotIn("in my group", feed_texts(self.client.get("/")))

    def test_liked_posts_are_marked(self):
        post = Post.objects.get(text="post of friend")
        Like.objects.create(user=self.me, post=post)
        self.client.force_login(self.me)
        self.assertEqual(self.client.get("/").context["liked_ids"], {post.pk})


class FeedPaginationTests(TestCase):
    def setUp(self):
        self.me = make_user("me")
        for i in range(12):
            Post.objects.create(author=self.me, text=f"p{i}")
        self.client.force_login(self.me)

    def test_ten_posts_per_page(self):
        self.assertEqual(len(self.client.get("/").context["posts"]), 10)
        self.assertEqual(len(self.client.get("/", {"page": 2}).context["posts"]), 2)

    def test_feed_is_newest_first_and_pages_continue_in_order(self):
        first = feed_texts(self.client.get("/"))
        second = feed_texts(self.client.get("/", {"page": 2}))
        self.assertEqual(first + second, [f"p{i}" for i in range(11, -1, -1)])

    def test_show_more_button_only_when_there_is_next_page(self):
        self.assertContains(self.client.get("/"), "data-show-more")
        self.assertNotContains(self.client.get("/", {"page": 2}), "data-show-more")

    def test_ajax_returns_fragment_and_has_next_header(self):
        first = self.client.get("/", **AJAX)
        self.assertEqual(first["X-Has-Next"], "1")
        self.assertContains(first, "<article")
        self.assertNotContains(first, "<nav")
        second = self.client.get("/", {"page": 2}, **AJAX)
        self.assertEqual(second["X-Has-Next"], "0")

    def test_ajax_pages_do_not_overlap(self):
        first = {p.pk for p in self.client.get("/", **AJAX).context["posts"]}
        second = {p.pk for p in self.client.get("/", {"page": 2}, **AJAX).context["posts"]}
        self.assertFalse(first & second)

    def test_page_beyond_the_end_is_not_a_server_error(self):
        self.assertLess(self.client.get("/", {"page": 99}).status_code, 500)


class WidgetTests(TestCase):
    def test_popular_users_sorted_by_followers(self):
        fan1, fan2 = make_user("fan1"), make_user("fan2")
        star, nobody = make_user("star"), make_user("nobody")
        Follow.objects.create(follower=fan1, following=star)
        Follow.objects.create(follower=fan2, following=star)
        names = [u.username for u in self.client.get("/").context["popular_users"]]
        self.assertEqual(names[0], "star")

    def test_popular_groups_sorted_by_members(self):
        owner = make_user("owner")
        small = Group.objects.create(name="Мала", owner=owner)
        big = Group.objects.create(name="Велика", owner=owner)
        for i in range(3):
            GroupMembership.objects.create(group=big, user=make_user(f"u{i}"))
        GroupMembership.objects.create(group=small, user=owner)
        names = [g.name for g in self.client.get("/").context["popular_groups"]]
        self.assertEqual(names, ["Велика", "Мала"])

    def test_trending_posts_sorted_by_likes(self):
        author, fan = make_user("author"), make_user("fan")
        quiet = Post.objects.create(author=author, text="quiet")
        hit = Post.objects.create(author=author, text="hit")
        Like.objects.create(user=fan, post=hit)
        texts = [p.text for p in self.client.get("/").context["trending_posts"]]
        self.assertEqual(texts, ["hit", "quiet"])


class SmokeTests(TestCase):

    def setUp(self):
        self.me = make_user("me")
        self.other = make_user("other")
        self.post = Post.objects.create(author=self.other, text="x")
        self.group = Group.objects.create(name="G", owner=self.me)
        GroupMembership.objects.create(group=self.group, user=self.me, role=GroupMembership.Role.ADMIN)
        Post.objects.create(author=self.me, group=self.group, text="in group")
        self.chat = Chat.objects.create(kind=Chat.Kind.PRIVATE)
        ChatMember.objects.create(chat=self.chat, user=self.me)
        ChatMember.objects.create(chat=self.chat, user=self.other)

    def public_pages(self):
        return [
            "/",
            reverse("login"),
            reverse("register"),
            reverse("user_list"),
            reverse("profile", args=["me"]),
            reverse("social:group_list"),
            reverse("social:group_detail", args=[self.group.pk]),
            reverse("social:group_members", args=[self.group.pk]),
            reverse("social:post_detail", args=[self.post.pk]),
        ]

    def private_pages(self):
        return [
            reverse("profile_edit"),
            reverse("friends"),
            reverse("social:post_create"),
            reverse("social:post_create_in_group", args=[self.group.pk]),
            reverse("social:group_create"),
            reverse("social:group_edit", args=[self.group.pk]),
            reverse("chat:list"),
            reverse("chat:detail", args=[self.chat.pk]),
            reverse("chat:group_create"),
            reverse("notifications:list"),
            reverse("notifications:settings"),
        ]

    def test_public_pages_for_anonymous(self):
        for url in self.public_pages():
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_all_pages_for_logged_in_user(self):
        self.client.force_login(self.me)
        for url in self.public_pages() + self.private_pages():
            with self.subTest(url=url):
                self.assertIn(self.client.get(url).status_code, (200, 302))

    def test_private_pages_redirect_anonymous_to_login(self):
        for url in self.private_pages():
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 302)
                self.assertIn(reverse("login"), response.url)

    def test_profile_pages_with_every_relation(self):
        self.client.force_login(self.me)
        url = reverse("profile", args=["other"])
        self.assertEqual(self.client.get(url).status_code, 200)            
        self.client.post(reverse("friend_request", args=["other"]))
        self.assertEqual(self.client.get(url).status_code, 200)            
        Friendship.objects.update(status=Friendship.Status.ACCEPTED)
        self.assertEqual(self.client.get(url).status_code, 200)            
        Follow.objects.create(follower=self.me, following=self.other)
        self.assertEqual(self.client.get(url).status_code, 200)            