from django.urls import path

from . import views

app_name = 'analytics'

urlpatterns = [
    path('', views.AnalyticsDashboardView.as_view(), name='index'),
    path('report/', views.SalesReportView.as_view(), name='report'),
]
