from django.urls import path, include
from . import views
from . import account_security_views as security_views

app_name = 'accounts'

urlpatterns = [
    # Authentification
    path('auth/login/', views.CustomTokenObtainPairView.as_view(), name='login'),
    path(
        'auth/login/passkey/begin/',
        security_views.PasskeyLoginBeginView.as_view(),
        name='login_passkey_begin',
    ),
    path(
        'auth/login/passkey/finish/',
        security_views.PasskeyLoginFinishView.as_view(),
        name='login_passkey_finish',
    ),
    path('auth/login/2fa/', security_views.TwoFactorVerifyView.as_view(), name='login_2fa'),
    path('auth/refresh/', views.CookieTokenRefreshView.as_view(), name='token_refresh'),
    path('auth/logout/', views.LogoutView.as_view(), name='logout'),
    path('auth/csrf/', views.csrf_ensure, name='csrf_ensure'),
    path('auth/register/', views.UserRegistrationView.as_view(), name='register'),
    
    # Activation de compte
    path('auth/activate/<uuid:token>/', views.AccountActivationView.as_view(), name='activate_account'),
    path('auth/resend-activation/', views.ResendActivationEmailView.as_view(), name='resend_activation'),

    # Mot de passe oublié
    path('auth/password-reset/', views.PasswordResetRequestView.as_view(), name='password_reset'),
    path(
        'auth/password-reset/confirm/',
        views.PasswordResetConfirmView.as_view(),
        name='password_reset_confirm',
    ),
    path(
        'auth/email-change/confirm/',
        views.EmailChangeConfirmView.as_view(),
        name='email_change_confirm',
    ),
    path(
        'auth/email-change/resend/',
        views.EmailChangeResendView.as_view(),
        name='email_change_resend',
    ),

    # Récupération 2FA
    path(
        'auth/2fa-recovery/',
        security_views.TwoFactorRecoveryRequestView.as_view(),
        name='2fa_recovery_request',
    ),
    path(
        'auth/2fa-recovery/confirm/',
        security_views.TwoFactorRecoveryConfirmView.as_view(),
        name='2fa_recovery_confirm',
    ),
    path(
        'auth/2fa-recovery/cancel/',
        security_views.TwoFactorRecoveryCancelView.as_view(),
        name='2fa_recovery_cancel',
    ),
    
    # Profil utilisateur
    path('profile/', views.UserProfileView.as_view(), name='user_profile'),
    path('profile/change-password/', views.PasswordChangeView.as_view(), name='change_password'),
    path('permissions/', views.user_permissions_view, name='user_permissions'),

    # Sécurité compte (passkeys / 2FA)
    path('security/', security_views.AccountSecurityStatusView.as_view(), name='security_status'),
    path(
        'security/passkey/register/begin/',
        security_views.PasskeyRegisterBeginView.as_view(),
        name='passkey_register_begin',
    ),
    path(
        'security/passkey/register/finish/',
        security_views.PasskeyRegisterFinishView.as_view(),
        name='passkey_register_finish',
    ),
    path(
        'security/passkey/delete/',
        security_views.PasskeyDeleteView.as_view(),
        name='passkey_delete',
    ),
    path('security/totp/begin/', security_views.TotpBeginView.as_view(), name='totp_begin'),
    path('security/totp/confirm/', security_views.TotpConfirmView.as_view(), name='totp_confirm'),
    path('security/totp/disable/', security_views.TotpDisableView.as_view(), name='totp_disable'),
    path(
        'security/totp/cancel-pending/',
        security_views.TotpCancelPendingView.as_view(),
        name='totp_cancel_pending',
    ),
    path(
        'security/backup-codes/regenerate/',
        security_views.BackupCodesRegenerateView.as_view(),
        name='backup_codes_regenerate',
    ),
    path(
        'security/2fa-recovery/cancel/',
        security_views.TwoFactorRecoveryCancelAuthenticatedView.as_view(),
        name='2fa_recovery_cancel_auth',
    ),
    
    # Préférences utilisateur
    path('preferences/', views.UserPreferencesView.as_view(), name='user_preferences'),
    path('bootstrap/', views.BootstrapView.as_view(), name='bootstrap'),
    path('app-settings/', views.AppSettingsView.as_view(), name='app_settings'),

    # Intégrations API multi-fournisseurs
    path('integrations/', include(('integrations.urls', 'integrations'))),
    
    # Gestion de session et déconnexion automatique
    path('session/info/', views.session_info, name='session_info'),
    path('session/extend/', views.extend_session, name='extend_session'),
    path('sessions/', views.ActiveSessionsView.as_view(), name='active_sessions'),
    
    # Historique et données
    path('login-history/', views.LoginHistoryView.as_view(), name='login_history'),
    path('export-data/', views.DataExportView.as_view(), name='export_data'),
    
    # Administration (admin seulement)
    path('admin/users/', views.AdminUserListView.as_view(), name='admin_user_list'),
    path('admin/users/<int:id>/', views.AdminUserDetailView.as_view(), name='admin_user_detail'),
    path('admin/users/<int:id>/deletion-preview/', views.AdminUserDeletionPreviewView.as_view(), name='admin_user_deletion_preview'),
    path('admin/users/bulk-delete/', views.AdminBulkDeleteUsersView.as_view(), name='admin_bulk_delete_users'),
    path('admin/stats/', views.admin_stats_view, name='admin_stats'),
    path('admin/system/stats/', views.SystemStatsView.as_view(), name='system_stats'),
    path('admin/system/backup/', views.create_system_backup, name='create_system_backup'),
    path('admin/system/clean-logs/', views.clean_system_logs, name='clean_system_logs'),
    path('admin/system/check-integrity/', views.check_system_integrity, name='check_system_integrity'),
    
    # Contact
    path('contact/', views.ContactView.as_view(), name='contact'),
]