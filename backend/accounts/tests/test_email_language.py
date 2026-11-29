"""Résolution de langue des e-mails : hors connexion / connecté / fallback en."""
from django.core import mail
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from accounts.email_language import (
    DEFAULT_EMAIL_LANG,
    email_template_path,
    resolve_email_language,
    to_email_content_language,
    with_lang_query,
)
from accounts.models import User, UserPreferences
from accounts.utils import create_password_reset_token, send_password_reset_email


class EmailLanguageHelperTests(TestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.user = User.objects.create_user(
            username='languser',
            email='lang@example.com',
            password='TestPass123!',
            is_active=True,
            is_verified=True,
        )
        UserPreferences.objects.update_or_create(user=self.user, defaults={'language': 'de'})

    def test_content_fallback_to_en_for_unsupported_ui_langs(self):
        self.assertEqual(to_email_content_language('ja'), 'en')
        self.assertEqual(to_email_content_language('it'), 'en')
        self.assertEqual(to_email_content_language('zh'), 'en')
        self.assertEqual(to_email_content_language('pt'), 'pt')
        self.assertEqual(DEFAULT_EMAIL_LANG, 'en')

    def test_logged_out_uses_accept_language_not_preferences(self):
        request = self.factory.post('/api/accounts/auth/password-reset/')
        request.META['HTTP_ACCEPT_LANGUAGE'] = 'es-ES,es;q=0.9'
        lang = resolve_email_language(
            request=request,
            user=self.user,
            authenticated=False,
        )
        self.assertEqual(lang, 'es')

    def test_logged_in_uses_user_preference(self):
        request = self.factory.post('/api/x')
        request.META['HTTP_ACCEPT_LANGUAGE'] = 'en-US'
        lang = resolve_email_language(
            request=request,
            user=self.user,
            authenticated=True,
        )
        self.assertEqual(lang, 'de')

    def test_ja_preference_becomes_en_content(self):
        prefs = UserPreferences.objects.get(user=self.user)
        prefs.language = 'ja'
        prefs.save(update_fields=['language'])
        self.user.refresh_from_db()
        lang = resolve_email_language(user=self.user, authenticated=True)
        self.assertEqual(lang, 'en')

    def test_template_paths(self):
        self.assertEqual(
            email_template_path('password_reset_email.html', 'fr'),
            'emails/password_reset_email.html',
        )
        self.assertEqual(
            email_template_path('password_reset_email.html', 'en'),
            'emails/en/password_reset_email.html',
        )
        self.assertEqual(
            email_template_path('password_reset_email.html', 'pt'),
            'emails/pt/password_reset_email.html',
        )

    def test_with_lang_query(self):
        self.assertEqual(
            with_lang_query('https://app.example/confirm/tok/', 'es'),
            'https://app.example/confirm/tok/?lang=es',
        )
        self.assertEqual(
            with_lang_query('https://app.example/x?foo=1', 'ja'),
            'https://app.example/x?foo=1&lang=en',
        )
        self.assertEqual(
            with_lang_query('https://app.example/x?lang=fr', 'es'),
            'https://app.example/x?lang=fr',
        )
        self.assertEqual(
            with_lang_query('https://app.example/x#sec', 'de'),
            'https://app.example/x?lang=de#sec',
        )


@override_settings(
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'],
)
class PasswordResetEmailLanguageTests(TestCase):
    def setUp(self):
        mail.outbox.clear()
        self.client = APIClient()
        self.user = User.objects.create_user(
            username='resetlang',
            email='resetlang@example.com',
            password='TestPass123!',
            is_active=True,
            is_verified=True,
            first_name='Ada',
        )
        UserPreferences.objects.update_or_create(user=self.user, defaults={'language': 'de'})

    def test_api_password_reset_uses_browser_language_not_preference(self):
        response = self.client.post(
            reverse('accounts:password_reset'),
            {'email': self.user.email},
            format='json',
            HTTP_ACCEPT_LANGUAGE='pt-BR,pt;q=0.9',
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertIn('palavra-passe', message.subject.lower())
        html = message.alternatives[0][0]
        self.assertIn('lang="pt"', html)
        self.assertIn('Redefinição', html)
        self.assertRegex(html, r'/reset-password/[^/"\']+/\?lang=pt')

    def test_direct_send_en_template_body(self):
        token = create_password_reset_token(self.user)
        send_password_reset_email(self.user, token, language='en')
        html = mail.outbox[0].alternatives[0][0]
        self.assertIn('lang="en"', html)
        self.assertIn('Password reset', html)
        self.assertNotIn('Réinitialisation', html)
        self.assertIn(f'/reset-password/{token.token}/?lang=en', html)
