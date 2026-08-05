from django.urls import path
from . import views

urlpatterns = [
    path('apply/', views.apply_od, name='apply_od'),
    path('history/', views.od_history, name='od_history'),
    path('requests/', views.od_requests, name='od_requests'),
    path('staff-history/', views.staff_history, name='staff_history'),
    path('approve/<int:pk>/<str:decision>/', views.approve_reject_od, name='approve_reject_od'),
    path('export/csv/<str:scope>/', views.export_od_csv, name='export_od_csv'),
    path('export/pdf/<str:scope>/', views.export_od_pdf, name='export_od_pdf'),
    path('<int:pk>/delete/', views.delete_od, name='delete_od'),
    path('<int:pk>/edit-remark/', views.edit_advisor_remark, name='edit_advisor_remark'),
    path('<int:pk>/upload-evidence/', views.upload_evidence, name='upload_evidence'),
    path('evidence/<int:pk>/delete/', views.delete_evidence, name='delete_evidence'),
    path('notifications/mark-read/', views.mark_all_notifications_read, name='mark_all_notifications_read'),
]
