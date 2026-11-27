from django.urls import path

from . import views

app_name = 'documents'

urlpatterns = [
    path('', views.index, name='index'),
    path('media/<path:path>', views.serve, name='serve'),
]
