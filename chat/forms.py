from django import forms
from django.contrib.auth import get_user_model

from .models import Chat

User = get_user_model()


class MessageForm(forms.Form):
    text = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 1, "placeholder": "Повідомлення..."}))
    file = forms.FileField(required=False)

    def clean(self):
        cleaned = super().clean()
        if not (cleaned.get("text") or "").strip() and not cleaned.get("file"):
            raise forms.ValidationError("Повідомлення порожнє.")
        return cleaned


class GroupChatForm(forms.ModelForm):
    members = forms.ModelMultipleChoiceField(queryset=User.objects.none(), label="Учасники")

    class Meta:
        model = Chat
        fields = ("title", "avatar")

    def __init__(self, *args, creator, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["title"].required = True
        self.fields["members"].queryset = User.objects.exclude(pk=creator.pk)