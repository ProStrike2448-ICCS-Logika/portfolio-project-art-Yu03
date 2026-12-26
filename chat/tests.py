import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from notifications.models import Notification

from .models import Chat, ChatMember, Message, MessageAttachment

User = get_user_model()
PASSWORD = "StrongPass123!"
TEMP_MEDIA = tempfile.mkdtemp()


def make_user(username, **kwargs):
    return User.objects.create_user(username=username, email=f"{username}@example.com", password=PASSWORD, **kwargs)


def make_private_chat(a, b):
    chat = Chat.objects.create(kind=Chat.Kind.PRIVATE, created_by=a)
    ChatMember.objects.create(chat=chat, user=a)
    ChatMember.objects.create(chat=chat, user=b)
    return chat


@override_settings(MEDIA_ROOT=TEMP_MEDIA)
class ChatTestCase(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEMP_MEDIA, ignore_errors=True)

    def setUp(self):
        self.me = make_user("me")
        self.other = make_user("other")
        self.client.force_login(self.me)


class PrivateChatTests(ChatTestCase):
    def test_start_private_chat_creates_chat_with_two_members(self):
        response = self.client.post(reverse("chat:start_private", args=["other"]))
        chat = Chat.objects.get()
        self.assertRedirects(response, reverse("chat:detail", args=[chat.pk]))
        self.assertEqual(chat.kind, Chat.Kind.PRIVATE)
        self.assertEqual(set(chat.members.all()), {self.me, self.other})

    def test_start_again_reuses_existing_chat(self):
        self.client.post(reverse("chat:start_private", args=["other"]))
        self.client.post(reverse("chat:start_private", args=["other"]))
        self.assertEqual(Chat.objects.count(), 1)

    def test_other_side_reuses_same_chat(self):
        self.client.post(reverse("chat:start_private", args=["other"]))
        self.client.force_login(self.other)
        self.client.post(reverse("chat:start_private", args=["me"]))
        self.assertEqual(Chat.objects.count(), 1)

    def test_cannot_write_to_yourself(self):
        self.client.post(reverse("chat:start_private", args=["me"]))
        self.assertEqual(Chat.objects.count(), 0)

    def test_start_is_post_only(self):
        self.assertEqual(self.client.get(reverse("chat:start_private", args=["other"])).status_code, 405)

    def test_three_people_do_not_share_private_chat(self):
        third = make_user("third")
        make_private_chat(self.me, third)
        self.client.post(reverse("chat:start_private", args=["other"]))
        self.assertEqual(Chat.objects.count(), 2)


class ChatAccessTests(ChatTestCase):
    def test_member_sees_chat(self):
        chat = make_private_chat(self.me, self.other)
        self.assertEqual(self.client.get(reverse("chat:detail", args=[chat.pk])).status_code, 200)

    def test_non_member_gets_404(self):
        chat = make_private_chat(self.other, make_user("third"))
        self.assertEqual(self.client.get(reverse("chat:detail", args=[chat.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("chat:detail", args=[chat.pk]), {"text": "hi"}).status_code, 404)
        self.assertEqual(Message.objects.count(), 0)

    def test_login_required(self):
        chat = make_private_chat(self.me, self.other)
        self.client.logout()
        self.assertEqual(self.client.get(reverse("chat:detail", args=[chat.pk])).status_code, 302)
        self.assertEqual(self.client.get(reverse("chat:list")).status_code, 302)


class MessageTests(ChatTestCase):
    def setUp(self):
        super().setUp()
        self.chat = make_private_chat(self.me, self.other)
        self.url = reverse("chat:detail", args=[self.chat.pk])

    def test_send_message(self):
        response = self.client.post(self.url, {"text": "  Привіт  "})
        self.assertRedirects(response, self.url)
        message = Message.objects.get()
        self.assertEqual((message.sender, message.chat, message.text), (self.me, self.chat, "Привіт"))

    def test_empty_message_is_rejected(self):
        response = self.client.post(self.url, {"text": "   "})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Message.objects.count(), 0)

    def test_photo_and_file_attachments(self):
        photo = SimpleUploadedFile("a.png", b"png", content_type="image/png")
        doc = SimpleUploadedFile("b.pdf", b"%PDF", content_type="application/pdf")
        self.client.post(self.url, {"text": "", "file": photo})
        self.client.post(self.url, {"text": "", "file": doc})
        kinds = sorted(MessageAttachment.objects.values_list("kind", flat=True))
        self.assertEqual(kinds, ["file", "photo"])

    def test_only_one_unread_notification_per_chat(self):
        self.client.post(self.url, {"text": "раз"})
        self.client.post(self.url, {"text": "два"})
        self.client.post(self.url, {"text": "три"})
        self.assertEqual(Notification.objects.filter(recipient=self.other, kind=Notification.Kind.MESSAGE).count(), 1)
        self.assertEqual(Notification.objects.filter(recipient=self.me).count(), 0)

    def test_opening_chat_marks_notification_and_chat_as_read(self):
        self.client.post(self.url, {"text": "привіт"})
        self.client.force_login(self.other)
        self.client.get(self.url)
        self.assertTrue(Notification.objects.get(recipient=self.other).is_read)
        self.assertIsNotNone(ChatMember.objects.get(chat=self.chat, user=self.other).last_read_at)

    def test_chat_list_shows_unread_count(self):
        Message.objects.create(chat=self.chat, sender=self.other, text="1")
        Message.objects.create(chat=self.chat, sender=self.other, text="2")
        Message.objects.create(chat=self.chat, sender=self.me, text="моє")
        items = self.client.get(reverse("chat:list")).context["items"]
        self.assertEqual(len(items), 1)
        self.assertEqual((items[0]["title"], items[0]["unread"]), ("other", 2))
        self.client.get(self.url)
        self.assertEqual(self.client.get(reverse("chat:list")).context["items"][0]["unread"], 0)


class GroupChatTests(ChatTestCase):
    def setUp(self):
        super().setUp()
        self.third = make_user("third")

    def create_group_chat(self):
        return self.client.post(reverse("chat:group_create"), {"title": "Команда", "members": [self.other.pk, self.third.pk]})

    def test_create_group_chat(self):
        self.create_group_chat()
        chat = Chat.objects.get()
        self.assertEqual((chat.kind, chat.title, chat.created_by), (Chat.Kind.GROUP, "Команда", self.me))
        self.assertEqual(chat.members.count(), 3)
        self.assertEqual(ChatMember.objects.get(chat=chat, user=self.me).role, ChatMember.Role.ADMIN)
        self.assertEqual(ChatMember.objects.get(chat=chat, user=self.other).role, ChatMember.Role.MEMBER)

    def test_title_and_members_are_required(self):
        self.client.post(reverse("chat:group_create"), {"title": "", "members": [self.other.pk]})
        self.client.post(reverse("chat:group_create"), {"title": "Без людей"})
        self.assertEqual(Chat.objects.count(), 0)

    def test_creator_is_not_in_members_choices(self):
        form = self.client.get(reverse("chat:group_create")).context["form"]
        self.assertNotIn(self.me, form.fields["members"].queryset)

    def test_leave_group_chat(self):
        self.create_group_chat()
        chat = Chat.objects.get()
        self.client.force_login(self.other)
        self.client.post(reverse("chat:leave", args=[chat.pk]))
        self.assertFalse(ChatMember.objects.filter(chat=chat, user=self.other).exists())
        self.assertEqual(chat.members.count(), 2)

    def test_last_member_leaving_deletes_chat(self):
        chat = Chat.objects.create(kind=Chat.Kind.GROUP, title="Соло", created_by=self.me)
        ChatMember.objects.create(chat=chat, user=self.me)
        self.client.post(reverse("chat:leave", args=[chat.pk]))
        self.assertEqual(Chat.objects.count(), 0)

    def test_cannot_leave_private_chat(self):
        chat = make_private_chat(self.me, self.other)
        self.assertEqual(self.client.post(reverse("chat:leave", args=[chat.pk])).status_code, 404)
        self.assertEqual(chat.members.count(), 2)

    def test_group_chat_title_in_list(self):
        self.create_group_chat()
        items = self.client.get(reverse("chat:list")).context["items"]
        self.assertEqual(items[0]["title"], "Команда")