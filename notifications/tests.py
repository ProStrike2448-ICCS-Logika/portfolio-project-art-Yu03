from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from chat.models import Chat, ChatMember
from social.models import Group, Post

from .models import Notification, NotificationSettings

User = get_user_model()
PASSWORD = "StrongPass123!"
Kind = Notification.Kind


def make_user(username, **kwargs):
    return User.objects.create_user(username=username, email=f"{username}@example.com", password=PASSWORD, **kwargs)


class NotificationTestCase(TestCase):
    def setUp(self):
        self.me = make_user("me")
        self.other = make_user("other")
        self.client.force_login(self.me)

    def notify(self, kind=Kind.FOLLOW, target=None, recipient=None):
        return Notification.objects.create(
            recipient=recipient or self.me, actor=self.other, kind=kind, target=target
        )


class NotificationListTests(NotificationTestCase):
    def test_login_required(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse("notifications:list")).status_code, 302)

    def test_list_shows_only_own_notifications(self):
        mine = self.notify()
        self.notify(recipient=self.other)
        response = self.client.get(reverse("notifications:list"))
        self.assertEqual(list(response.context["notifications"]), [mine])

    def test_unread_count(self):
        self.notify()
        self.notify()
        read = self.notify()
        read.is_read = True
        read.save()
        self.assertEqual(self.client.get(reverse("notifications:list")).context["unread_count"], 2)

    def test_generic_target_is_resolved(self):
        post = Post.objects.create(author=self.me, text="x")
        n = self.notify(Kind.LIKE, target=post)
        self.assertEqual(Notification.objects.get(pk=n.pk).target, post)


class NotificationOpenTests(NotificationTestCase):
    def assert_opens_to(self, n, url):
        response = self.client.get(reverse("notifications:open", args=[n.pk]))
        self.assertRedirects(response, url, fetch_redirect_response=False)
        n.refresh_from_db()
        self.assertTrue(n.is_read)

    def test_like_comment_share_go_to_post(self):
        post = Post.objects.create(author=self.me, text="x")
        for kind in (Kind.LIKE, Kind.COMMENT, Kind.SHARE):
            self.assert_opens_to(self.notify(kind, target=post), reverse("social:post_detail", args=[post.pk]))

    def test_message_goes_to_chat(self):
        chat = Chat.objects.create(kind=Chat.Kind.PRIVATE)
        ChatMember.objects.create(chat=chat, user=self.me)
        self.assert_opens_to(self.notify(Kind.MESSAGE, target=chat), reverse("chat:detail", args=[chat.pk]))

    def test_group_goes_to_group(self):
        group = Group.objects.create(name="G", owner=self.me)
        self.assert_opens_to(self.notify(Kind.GROUP, target=group), reverse("social:group_detail", args=[group.pk]))

    def test_friend_request_goes_to_friends_page(self):
        self.assert_opens_to(self.notify(Kind.FRIEND_REQUEST), reverse("friends"))

    def test_follow_goes_to_actor_profile(self):
        self.assert_opens_to(self.notify(Kind.FOLLOW), reverse("profile", args=["other"]))

    def test_deleted_target_falls_back_to_actor_profile(self):
        post = Post.objects.create(author=self.me, text="x")
        n = self.notify(Kind.LIKE, target=post)
        post.delete()
        self.assert_opens_to(n, reverse("profile", args=["other"]))

    def test_cannot_open_someone_elses_notification(self):
        foreign = self.notify(recipient=self.other)
        self.assertEqual(self.client.get(reverse("notifications:open", args=[foreign.pk])).status_code, 404)
        foreign.refresh_from_db()
        self.assertFalse(foreign.is_read)


class ReadAllAndSettingsTests(NotificationTestCase):
    def test_read_all_marks_only_own(self):
        a, b = self.notify(), self.notify()
        foreign = self.notify(recipient=self.other)
        self.client.post(reverse("notifications:read_all"))
        a.refresh_from_db(), b.refresh_from_db(), foreign.refresh_from_db()
        self.assertTrue(a.is_read and b.is_read)
        self.assertFalse(foreign.is_read)

    def test_read_all_is_post_only(self):
        self.assertEqual(self.client.get(reverse("notifications:read_all")).status_code, 405)

    def test_settings_page_creates_defaults_with_everything_on(self):
        self.assertEqual(self.client.get(reverse("notifications:settings")).status_code, 200)
        prefs = NotificationSettings.objects.get(user=self.me)
        self.assertTrue(all([prefs.messages, prefs.friend_requests, prefs.comments, prefs.likes, prefs.group_events]))

    def test_settings_update(self):
        self.client.post(reverse("notifications:settings"), {"likes": "on", "comments": "on"})
        prefs = NotificationSettings.objects.get(user=self.me)
        self.assertTrue(prefs.likes and prefs.comments)
        self.assertFalse(prefs.messages or prefs.friend_requests or prefs.group_events)