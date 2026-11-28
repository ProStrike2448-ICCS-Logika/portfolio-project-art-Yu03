from django.contrib import admin

from .models import Notification, NotificationSettings


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("id", "recipient", "actor", "kind", "is_read", "created_at")
    list_filter = ("kind", "is_read")


admin.site.register(NotificationSettings)