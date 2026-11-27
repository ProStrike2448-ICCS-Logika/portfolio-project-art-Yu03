from django.contrib import admin
from django.contrib.auth.admin import UserAdmin 
from .models import User, Friendship, Follow
# Register your models here.
admin.site.register(User, UserAdmin)
admin.site.register(Friendship)
admin.site.register(Follow)