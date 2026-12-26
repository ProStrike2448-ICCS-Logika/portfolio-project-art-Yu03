from django import forms

from .models import Comment, Group, Post, Review


class PostForm(forms.ModelForm):
    media = forms.FileField(required=False, label="Фото або відео")

    class Meta:
        model = Post
        fields = ("text", "link")
        widgets = {"text": forms.Textarea(attrs={"rows": 3})}

    def clean_media(self):
        file = self.cleaned_data.get("media")
        if file and not file.content_type.startswith(("image/", "video/")):
            raise forms.ValidationError("Дозволені лише фото та відео.")
        return file

    def clean(self):
        cleaned = super().clean()
        if not (cleaned.get("text") or cleaned.get("link") or cleaned.get("media")):
            raise forms.ValidationError("Додайте текст, посилання або файл.")
        return cleaned


class CommentForm(forms.ModelForm):
    class Meta:
        model = Comment
        fields = ("text",)
        widgets = {"text": forms.Textarea(attrs={"rows": 2})}


class GroupForm(forms.ModelForm):
    class Meta:
        model = Group
        fields = ("name", "description", "avatar")
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}


class ReviewForm(forms.ModelForm):
    class Meta:
        model = Review
        fields = ("rating", "text")
        widgets = {
            "rating": forms.RadioSelect(choices=[(i, str(i)) for i in range(1, 6)]),
            "text": forms.Textarea(attrs={"rows": 3}),
        }