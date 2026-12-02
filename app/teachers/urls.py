from django.urls import path

from . import views


app_name = 'teachers'

urlpatterns = [
    path('login/', views.teacher_login, name='login'),
    path('logout/', views.teacher_logout, name='logout'),
    path('', views.teacher_dashboard, name='dashboard'),
    path('kata-sandi/', views.teacher_password_change, name='password_change'),
]
