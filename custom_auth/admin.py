from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Follow, Friendship, User


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = ("username", "email", "role", "is_active", "last_seen")
    list_filter = ("role", "is_active", "is_staff")
    search_fields = ("username", "email")
    fieldsets = UserAdmin.fieldsets + (
        ("ETelegram", {"fields": ("role", "avatar", "cover", "bio", "birth_date", "last_seen")}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        ("ETelegram", {"fields": ("email", "role")}),
    )


@admin.register(Friendship)
class FriendshipAdmin(admin.ModelAdmin):
    list_display = ("from_user", "to_user", "status", "created_at")
    list_filter = ("status",)
    search_fields = ("from_user__username", "to_user__username")


@admin.register(Follow)
class FollowAdmin(admin.ModelAdmin):
    list_display = ("follower", "following", "created_at")
    search_fields = ("follower__username", "following__username")