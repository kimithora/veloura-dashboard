from django.urls import path

from . import views

app_name = 'notifications'

urlpatterns = [
    path('', views.NotificationListView.as_view(), name='index'),
    path('read-all/', views.MarkAllReadView.as_view(), name='read_all'),
    path('<int:pk>/read/', views.mark_read, name='read'),
]
