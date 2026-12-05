from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import ListView, UpdateView

from .forms import NotificationSettingsForm
from .models import Notification, NotificationSettings


class NotificationListView(LoginRequiredMixin, ListView):
    template_name = "notifications/notification_list.html"
    context_object_name = "notifications"
    paginate_by = 20

    def get_queryset(self):
        return Notification.objects.filter(recipient=self.request.user).select_related("actor")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["unread_count"] = Notification.objects.filter(recipient=self.request.user, is_read=False).count()
        return context


class NotificationOpenView(LoginRequiredMixin, View):

    def get(self, request, pk):
        n = get_object_or_404(Notification, pk=pk, recipient=request.user)
        n.is_read = True
        n.save()

        Kind = Notification.Kind
        target = n.target  # None, якщо об'єкт уже видалили
        if n.kind == Kind.MESSAGE and target:
            return redirect("chat:detail", pk=target.pk)
        if n.kind in (Kind.LIKE, Kind.COMMENT, Kind.SHARE) and target:
            return redirect("social:post_detail", pk=target.pk)
        if n.kind == Kind.GROUP and target:
            return redirect("social:group_detail", pk=target.pk)
        if n.kind == Kind.FRIEND_REQUEST:
            return redirect("friends")
        return redirect("profile", username=n.actor.username)


class ReadAllView(LoginRequiredMixin, View):
    http_method_names = ["post"]

    def post(self, request):
        Notification.objects.filter(recipient=request.user, is_read=False).update(is_read=True)
        return redirect("notifications:list")


class NotificationSettingsView(LoginRequiredMixin, UpdateView):
    form_class = NotificationSettingsForm
    template_name = "notifications/settings.html"
    success_url = reverse_lazy("notifications:settings")

    def get_object(self, queryset=None):
        settings_obj, _ = NotificationSettings.objects.get_or_create(user=self.request.user)
        return settings_obj

    def form_valid(self, form):
        messages.success(self.request, "Налаштування збережено.")
        return super().form_valid(form)