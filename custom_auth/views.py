from django.contrib.auth.views import LoginView, LogoutView
from django.views.generic import CreateView
from django.urls import reverse_lazy
from .forms import CustomUserCreationForm
from django.contrib.auth import login
from django.shortcuts import redirect
from django.forms import BaseModelForm

class CustomLoginView(LoginView):
    template_name = "auth/login.html"
    redirect_authenticated_user = True
    
    
class CustomLogoutView(LogoutView):
    next_page = "login"
    
class CustomRegisterView(CreateView):
    template_name = "auth/register.html"
    form_class = CustomUserCreationForm
    
    def form_valid(self, form, BaseModelForm): 
        user = form.save()
        login(self.request, user)  
        return redirect(reverse_lazy('eTelegram:index'))  