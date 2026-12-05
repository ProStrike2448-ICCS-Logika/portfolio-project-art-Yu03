from django import forms

from .models import NotificationSettings


class NotificationSettingsForm(forms.ModelForm):
    class Meta:
        model = NotificationSettings
        exclude = ("user",)
        labels = {
            "messages": "Нові повідомлення",
            "friend_requests": "Запити в друзі",
            "comments": "Коментарі",
            "likes": "Лайки",
            "group_events": "Події в групах",
        }