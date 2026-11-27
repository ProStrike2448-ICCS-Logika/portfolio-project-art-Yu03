from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.db import models

User = settings.AUTH_USER_MODEL


class Notification(models.Model):
    class Kind(models.TextChoices):
        MESSAGE = "message", "Нове повідомлення"
        FRIEND_REQUEST = "friend_request", "Запит у друзі"
        FRIEND_ACCEPTED = "friend_accepted", "Запит прийнято"
        FOLLOW = "follow", "Нова підписка"
        COMMENT = "comment", "Коментар"
        LIKE = "like", "Лайк"
        SHARE = "share", "Поширення"
        GROUP = "group", "Подія в групі"

    recipient = models.ForeignKey(User, on_delete=models.CASCADE, related_name="notifications")
    actor = models.ForeignKey(User, on_delete=models.CASCADE, related_name="+")
    kind = models.CharField(max_length=20, choices=Kind.choices)
    # Посилання на будь-який об'єкт (пост, повідомлення, запит у друзі...)
    target_ct = models.ForeignKey(ContentType, on_delete=models.CASCADE, null=True, blank=True)
    target_id = models.PositiveBigIntegerField(null=True, blank=True)
    target = GenericForeignKey("target_ct", "target_id")
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["recipient", "is_read"])]


class NotificationSettings(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="notification_settings")
    messages = models.BooleanField(default=True)
    friend_requests = models.BooleanField(default=True)
    comments = models.BooleanField(default=True)
    likes = models.BooleanField(default=True)
    group_events = models.BooleanField(default=True)