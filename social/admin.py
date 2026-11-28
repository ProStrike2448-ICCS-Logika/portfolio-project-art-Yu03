from django.contrib import admin

from .models import Comment, Group, GroupMembership, Like, Post, PostMedia, Review, Share


class GroupMembershipInline(admin.TabularInline):
    model = GroupMembership
    extra = 0


@admin.register(Group)
class GroupAdmin(admin.ModelAdmin):
    list_display = ("name", "owner", "created_at")
    search_fields = ("name",)
    inlines = [GroupMembershipInline]


class PostMediaInline(admin.TabularInline):
    model = PostMedia
    extra = 0


@admin.register(Post)
class PostAdmin(admin.ModelAdmin):
    list_display = ("id", "author", "group", "created_at")
    list_filter = ("group",)
    search_fields = ("text", "author__username")
    inlines = [PostMediaInline]


@admin.register(Comment)
class CommentAdmin(admin.ModelAdmin):
    list_display = ("id", "author", "post", "created_at")
    search_fields = ("text", "author__username")


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ("id", "author", "post", "group", "rating", "created_at")
    list_filter = ("rating",)
    search_fields = ("text", "author__username")


admin.site.register(Like)
admin.site.register(Share)