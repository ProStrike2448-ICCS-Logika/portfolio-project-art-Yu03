from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import F, Max
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views import View
from django.views.generic import CreateView, ListView
from rest_framework import generics
from . import models, serializers
from notifications.models import Notification

from .forms import GroupChatForm, MessageForm
from .models import Chat, ChatMember, Message, MessageAttachment

User = get_user_model()


def chat_title(chat, user):
    if chat.kind == Chat.Kind.GROUP:
        return chat.title
    other = chat.chat_members.exclude(user=user).select_related("user").first()
    return other.user.username if other else "Порожній чат"


class ChatListView(LoginRequiredMixin, ListView):
    template_name = "chat/chat_list.html"
    context_object_name = "chats"

    def get_queryset(self):
        return (
            Chat.objects.filter(chat_members__user=self.request.user)
            .annotate(last_at=Max("messages__created_at"))
            .order_by(F("last_at").desc(nulls_last=True), "-created_at")
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        items = []
        for chat in context["chats"]:
            mine = chat.chat_members.get(user=user)
            unread = chat.messages.exclude(sender=user)
            if mine.last_read_at:
                unread = unread.filter(created_at__gt=mine.last_read_at)
            items.append(
                {
                    "chat": chat,
                    "title": chat_title(chat, user),
                    "last_message": chat.messages.order_by("-created_at").first(),
                    "unread": unread.count(),
                }
            )
        context["items"] = items
        return context


class ChatDetailView(LoginRequiredMixin, View):
    

    template_name = "chat/chat_detail.html"

    def get_chat(self, request, pk):
        return get_object_or_404(Chat, pk=pk, chat_members__user=request.user)

    def get(self, request, pk):
        chat = self.get_chat(request, pk)
        return self.show(request, chat, MessageForm())

    def post(self, request, pk):
        chat = self.get_chat(request, pk)
        form = MessageForm(request.POST, request.FILES)
        if not form.is_valid():
            return self.show(request, chat, form)

        message = Message.objects.create(chat=chat, sender=request.user, text=form.cleaned_data["text"].strip())
        file = form.cleaned_data.get("file")
        if file:
            if file.content_type.startswith("image/"):
                kind = "photo"
            elif file.content_type.startswith("video/"):
                kind = "video"
            else:
                kind = "file"
            MessageAttachment.objects.create(message=message, file=file, kind=kind)

        for member in chat.chat_members.exclude(user=request.user).select_related("user"):
            already = Notification.objects.filter(
                recipient=member.user, kind=Notification.Kind.MESSAGE, target_id=chat.pk, is_read=False
            ).exists()
            if not already:  # одне непрочитане сповіщення на чат, а не на кожне повідомлення
                Notification.objects.create(
                    recipient=member.user, actor=request.user, kind=Notification.Kind.MESSAGE, target=chat
                )
        return redirect("chat:detail", pk=pk)

    def show(self, request, chat, form):
        ChatMember.objects.filter(chat=chat, user=request.user).update(last_read_at=timezone.now())
        Notification.objects.filter(
            recipient=request.user, kind=Notification.Kind.MESSAGE, target_id=chat.pk, is_read=False
        ).update(is_read=True)

        latest = chat.messages.select_related("sender").prefetch_related("attachments").order_by("-created_at")[:100]
        context = {
            "chat": chat,
            "title": chat_title(chat, request.user),
            "chat_messages": list(latest)[::-1],
            "members": chat.chat_members.select_related("user"),
            "form": form,
        }
        return render(request, self.template_name, context)


class StartPrivateChatView(LoginRequiredMixin, View):
    http_method_names = ["post"]

    def post(self, request, username):
        other = get_object_or_404(User, username=username)
        if other == request.user:
            messages.error(request, "Не можна писати самому собі.")
            return redirect("chat:list")

        chat = (
            Chat.objects.filter(kind=Chat.Kind.PRIVATE, chat_members__user=request.user)
            .filter(chat_members__user=other)
            .first()
        )
        if chat is None:
            chat = Chat.objects.create(kind=Chat.Kind.PRIVATE, created_by=request.user)
            ChatMember.objects.create(chat=chat, user=request.user)
            ChatMember.objects.create(chat=chat, user=other)
        return redirect("chat:detail", pk=chat.pk)


class GroupChatCreateView(LoginRequiredMixin, CreateView):
    form_class = GroupChatForm
    template_name = "chat/group_chat_form.html"

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["creator"] = self.request.user
        return kwargs

    def form_valid(self, form):
        chat = form.save(commit=False)
        chat.kind = Chat.Kind.GROUP
        chat.created_by = self.request.user
        chat.save()
        ChatMember.objects.create(chat=chat, user=self.request.user, role=ChatMember.Role.ADMIN)
        for user in form.cleaned_data["members"]:
            ChatMember.objects.create(chat=chat, user=user)
        self.object = chat
        return redirect("chat:detail", pk=chat.pk)


class LeaveChatView(LoginRequiredMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        chat = get_object_or_404(Chat, pk=pk, kind=Chat.Kind.GROUP, chat_members__user=request.user)
        ChatMember.objects.filter(chat=chat, user=request.user).delete()
        if not chat.chat_members.exists():
            chat.delete()
        messages.info(request, "Ви покинули чат.")
        return redirect("chat:list")
    
    
class MessageListAPI(generics.ListAPIView):
    queryset = models.Message.objects.all()
    serializer_class = serializers.MessageSerializer
    
    
class MessageDetailAPI(generics.CreateAPIView):
    queryset = models.Message.objects.all()
    serializer_class = serializers.MessageSerializer
    