from django.contrib import admin

from .models import Chat, ChatMember, Message, MessageAttachment


class ChatMemberInline(admin.TabularInline):
    model = ChatMember
    extra = 0


@admin.register(Chat)
class ChatAdmin(admin.ModelAdmin):
    list_display = ("id", "kind", "title", "created_by", "created_at")
    list_filter = ("kind",)
    inlines = [ChatMemberInline]


class MessageAttachmentInline(admin.TabularInline):
    model = MessageAttachment
    extra = 0


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ("id", "chat", "sender", "created_at")
    search_fields = ("text", "sender__username")
    inlines = [MessageAttachmentInline]