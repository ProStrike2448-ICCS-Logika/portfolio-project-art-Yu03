from django.conf import settings
from django.db import models

User = settings.AUTH_USER_MODEL


class Chat(models.Model):
    class Kind(models.TextChoices):
        PRIVATE = "private", "Приватний"
        GROUP = "group", "Груповий"

    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.PRIVATE)
    title = models.CharField(max_length=100, blank=True)  # лише для групових
    avatar = models.ImageField(upload_to="chats/", blank=True, null=True)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name="created_chats")
    members = models.ManyToManyField(User, through="ChatMember", related_name="chats")
    created_at = models.DateTimeField(auto_now_add=True)


class ChatMember(models.Model):
    class Role(models.TextChoices):
        MEMBER = "member", "Учасник"
        ADMIN = "admin", "Адмін чату"

    chat = models.ForeignKey(Chat, on_delete=models.CASCADE, related_name="chat_members")
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="chat_memberships")
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.MEMBER)
    last_read_at = models.DateTimeField(null=True, blank=True)  # для лічильника непрочитаних
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["chat", "user"], name="unique_chat_member")]


class Message(models.Model):
    chat = models.ForeignKey(Chat, on_delete=models.CASCADE, related_name="messages")
    sender = models.ForeignKey(User, on_delete=models.CASCADE, related_name="sent_messages")
    text = models.TextField(blank=True)
    reply_to = models.ForeignKey("self", on_delete=models.SET_NULL, null=True, blank=True, related_name="replies")
    created_at = models.DateTimeField(auto_now_add=True)
    edited_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [models.Index(fields=["chat", "created_at"])]


class MessageAttachment(models.Model):
    class Kind(models.TextChoices):
        PHOTO = "photo", "Фото"
        VIDEO = "video", "Відео"
        FILE = "file", "Файл"

    message = models.ForeignKey(Message, on_delete=models.CASCADE, related_name="attachments")
    file = models.FileField(upload_to="chat_files/")
    kind = models.CharField(max_length=5, choices=Kind.choices, default=Kind.FILE)