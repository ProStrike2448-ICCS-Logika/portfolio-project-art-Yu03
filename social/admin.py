from django.contrib import admin
from .models import Group, Post, Comment, Like, Share, Review
# Register your models here.
admin.site.register(Group)
admin.site.register(Post)
admin.site.register(Comment)
admin.site.register(Like)
admin.site.register(Share)
admin.site.register(Review)