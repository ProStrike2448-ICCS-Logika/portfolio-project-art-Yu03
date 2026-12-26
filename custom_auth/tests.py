from django.test import TestCase

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from notifications.models import Notification

from .models import Follow, Friendship

User = get_user_model()
PASSWORD = "StrongPass123!"


def make_user(username, **kwargs):
    return User.objects.create_user(username=username, email=f"{username}@example.com", password=PASSWORD, **kwargs)


class RegisterLoginTests(TestCase):
    def test_register_creates_user_and_logs_in(self):
        response = self.client.post(
            reverse("register"),
            {"username": "artem", "email": "artem@example.com", "password1": PASSWORD, "password2": PASSWORD},
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(User.objects.filter(username="artem").exists())
        self.assertIn("_auth_user_id", self.client.session)

    def test_register_duplicate_email_rejected(self):
        User.objects.create_user("old", "same@example.com", PASSWORD)
        response = self.client.post(
            reverse("register"),
            {"username": "new", "email": "SAME@example.com", "password1": PASSWORD, "password2": PASSWORD},
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username="new").exists())
        self.assertIn("email", response.context["form"].errors)

    def test_register_passwords_must_match(self):
        response = self.client.post(
            reverse("register"),
            {"username": "artem", "email": "a@example.com", "password1": PASSWORD, "password2": "other-Pass-1"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(User.objects.count(), 0)

    def test_logged_in_user_is_redirected_from_register(self):
        self.client.force_login(make_user("artem"))
        self.assertEqual(self.client.get(reverse("register")).status_code, 302)

    def test_login_with_correct_password(self):
        make_user("artem")
        response = self.client.post(reverse("login"), {"username": "artem", "password": PASSWORD})
        self.assertEqual(response.status_code, 302)
        self.assertIn("_auth_user_id", self.client.session)

    def test_login_with_wrong_password(self):
        make_user("artem")
        response = self.client.post(reverse("login"), {"username": "artem", "password": "wrong"})
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_logout_is_post_only_and_logs_out(self):
        self.client.force_login(make_user("artem"))
        self.assertEqual(self.client.get(reverse("logout")).status_code, 405)
        self.client.post(reverse("logout"))
        self.assertNotIn("_auth_user_id", self.client.session)


class ProfileTests(TestCase):
    def setUp(self):
        self.user = make_user("artem")

    def test_profile_page_is_public(self):
        response = self.client.get(reverse("profile", args=["artem"]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "artem")

    def test_unknown_profile_is_404(self):
        self.assertEqual(self.client.get(reverse("profile", args=["nobody"])).status_code, 404)

    def test_edit_requires_login(self):
        response = self.client.get(reverse("profile_edit"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response.url)

    def test_edit_updates_profile(self):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("profile_edit"),
            {"first_name": "Артем", "last_name": "Ю", "email": "artem@example.com", "bio": "Привіт!"},
        )
        self.assertRedirects(response, reverse("profile", args=["artem"]))
        self.user.refresh_from_db()
        self.assertEqual(self.user.bio, "Привіт!")
        self.assertEqual(self.user.first_name, "Артем")

    def test_edit_rejects_email_of_another_user(self):
        make_user("other")
        self.client.force_login(self.user)
        response = self.client.post(reverse("profile_edit"), {"email": "other@example.com"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("email", response.context["form"].errors)

    def test_user_list_search_and_excludes_self(self):
        make_user("maria")
        make_user("petro")
        self.client.force_login(self.user)
        response = self.client.get(reverse("user_list"), {"q": "mar"})
        names = [u.username for u in response.context["people"]]
        self.assertEqual(names, ["maria"])
        names_all = [u.username for u in self.client.get(reverse("user_list")).context["people"]]
        self.assertNotIn("artem", names_all)


class FriendshipTests(TestCase):
    def setUp(self):
        self.me = make_user("me")
        self.other = make_user("other")
        self.client.force_login(self.me)

    def send_request(self):
        return self.client.post(reverse("friend_request", args=["other"]))

    def test_send_request_creates_pending_and_notification(self):
        self.send_request()
        fr = Friendship.objects.get()
        self.assertEqual((fr.from_user, fr.to_user, fr.status), (self.me, self.other, Friendship.Status.PENDING))
        n = Notification.objects.get()
        self.assertEqual((n.recipient, n.actor, n.kind), (self.other, self.me, Notification.Kind.FRIEND_REQUEST))

    def test_request_is_post_only(self):
        self.assertEqual(self.client.get(reverse("friend_request", args=["other"])).status_code, 405)

    def test_cannot_friend_yourself(self):
        self.client.post(reverse("friend_request", args=["me"]))
        self.assertEqual(Friendship.objects.count(), 0)

    def test_duplicate_and_reverse_requests_are_ignored(self):
        self.send_request()
        self.send_request()
        self.client.force_login(self.other)
        self.client.post(reverse("friend_request", args=["me"]))
        self.assertEqual(Friendship.objects.count(), 1)

    def test_receiver_accepts_request(self):
        self.send_request()
        fr = Friendship.objects.get()
        self.client.force_login(self.other)
        self.client.post(reverse("friend_accept", args=[fr.pk]))
        fr.refresh_from_db()
        self.assertEqual(fr.status, Friendship.Status.ACCEPTED)
        self.assertTrue(
            Notification.objects.filter(recipient=self.me, kind=Notification.Kind.FRIEND_ACCEPTED).exists()
        )

    def test_sender_cannot_accept_own_request(self):
        self.send_request()
        fr = Friendship.objects.get()
        response = self.client.post(reverse("friend_accept", args=[fr.pk]))
        self.assertEqual(response.status_code, 404)
        fr.refresh_from_db()
        self.assertEqual(fr.status, Friendship.Status.PENDING)

    def test_participant_can_delete_but_stranger_cannot(self):
        self.send_request()
        fr = Friendship.objects.get()
        stranger = make_user("stranger")
        self.client.force_login(stranger)
        self.assertEqual(self.client.post(reverse("friend_delete", args=[fr.pk])).status_code, 404)
        self.client.force_login(self.other)  # одержувач відхиляє запит
        self.client.post(reverse("friend_delete", args=[fr.pk]))
        self.assertEqual(Friendship.objects.count(), 0)

    def test_friends_page_lists_friends(self):
        Friendship.objects.create(from_user=self.other, to_user=self.me, status=Friendship.Status.ACCEPTED)
        response = self.client.get(reverse("friends"))
        self.assertEqual([p.username for _, p in response.context["friends"]], ["other"])

    def test_db_forbids_friendship_with_self(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Friendship.objects.create(from_user=self.me, to_user=self.me)


class FollowTests(TestCase):
    def setUp(self):
        self.me = make_user("me")
        self.other = make_user("other")
        self.client.force_login(self.me)

    def test_follow_creates_record_and_notification(self):
        self.client.post(reverse("follow", args=["other"]))
        self.client.post(reverse("follow", args=["other"]))  # повторно — без дубля
        self.assertEqual(Follow.objects.filter(follower=self.me, following=self.other).count(), 1)
        self.assertEqual(Notification.objects.filter(kind=Notification.Kind.FOLLOW).count(), 1)

    def test_cannot_follow_self(self):
        self.client.post(reverse("follow", args=["me"]))
        self.assertEqual(Follow.objects.count(), 0)

    def test_unfollow(self):
        Follow.objects.create(follower=self.me, following=self.other)
        self.client.post(reverse("unfollow", args=["other"]))
        self.assertEqual(Follow.objects.count(), 0)

    def test_follow_requires_login(self):
        self.client.logout()
        response = self.client.post(reverse("follow", args=["other"]))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Follow.objects.count(), 0)