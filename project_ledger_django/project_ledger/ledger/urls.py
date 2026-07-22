from django.urls import path

from . import views

urlpatterns = [
    path('', views.home_redirect, name='home'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('evaluate/<int:batch_id>/', views.evaluation_sheet, name='evaluation_sheet'),
    path('reports/', views.reports_home, name='reports_home'),
    path('reports/consolidated/<int:batch_id>/', views.report_consolidated, name='report_consolidated'),
    path('reports/individual/<int:batch_id>/<int:student_id>/', views.report_individual, name='report_individual'),
]
