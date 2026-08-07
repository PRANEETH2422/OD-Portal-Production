from django.urls import path
from django.contrib.auth import views as auth_views
from . import views

urlpatterns = [
    path('register/', views.register, name='register'),
    path('login/', views.custom_login, name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('session-expired/', views.session_expired, name='session_expired'),
    path('forgot-password/', views.forgot_password_request, name='forgot_password_request'),
    path('forgot-password/verify/', views.forgot_password_verify, name='forgot_password_verify'),
    path('profile/', views.profile_view, name='profile_view'),
    path('dashboard/redirect/', views.dashboard_redirect, name='dashboard_redirect'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('upload-students/', views.upload_students, name='upload_students'),
    path('change-password/', views.change_password, name='change_password'),
    path('student/add/', views.advisor_add_student, name='advisor_add_student'),
    path('student/edit/<int:student_id>/', views.advisor_edit_student, name='advisor_edit_student'),
    path('student/delete/<int:student_id>/', views.advisor_delete_student, name='advisor_delete_student'),
    path('admin/dashboard/', views.admin_dashboard, name='admin_dashboard'),
    path('admin/user/create/', views.admin_create_user, name='admin_create_user'),
    path('admin/user/edit/<int:user_id>/', views.admin_edit_user, name='admin_edit_user'),
    path('admin/user/delete/<int:user_id>/', views.admin_delete_user, name='admin_delete_user'),
    path('admin/batch-users/', views.admin_batch_user_action, name='admin_batch_user_action'),
    path('admin/override-od/<int:od_id>/', views.admin_override_od, name='admin_override_od'),
    path('admin/update-secret-key/', views.admin_update_secret_key, name='admin_update_secret_key'),
    path('admin/purge-evidence/', views.admin_purge_expired_evidence, name='admin_purge_expired_evidence'),
]

