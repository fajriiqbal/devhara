from django.urls import path
from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('siswa/login/', views.student_login, name='student_login'),
    path('siswa/logout/', views.student_logout, name='student_logout'),
    path('siswa/', views.student_dashboard, name='student_dashboard'),
    path('siswa/profil/', views.student_profile, name='student_profile'),
    path('monitoring-bendahara/', views.monitoring_bendahara, name='monitoring_bendahara'),
]
