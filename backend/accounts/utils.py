"""
Utilitaires pour l'application accounts
"""
from __future__ import annotations

import ipaddress
import logging
from datetime import timedelta
from typing import Optional

from django.core.mail import send_mail
from django.utils import timezone
from django.utils.html import strip_tags

from .email_branding import frontend_base_url, render_email, send_branded_html_email
from .email_language import (
    email_template_path,
    resolve_email_language,
    to_email_content_language,
    with_lang_query,
)
from .models import EmailActivationToken, PasswordResetToken, User

logger = logging.getLogger(__name__)

ACTIVATION_SUBJECTS = {
    'fr': 'Activez votre compte K&C Trading Journal',
    'en': 'Activate your K&C Trading Journal account',
    'es': 'Activa tu cuenta K&C Trading Journal',
    'de': 'Aktivieren Sie Ihr K&C Trading Journal Konto',
    'pt': 'Ative a sua conta K&C Trading Journal',
}

PASSWORD_RESET_SUBJECTS = {
    'fr': 'Réinitialisation de votre mot de passe K&C Trading Journal',
    'en': 'Reset your K&C Trading Journal password',
    'es': 'Restablece tu contraseña K&C Trading Journal',
    'de': 'Passwort zurücksetzen — K&C Trading Journal',
    'pt': 'Redefinição da sua palavra-passe K&C Trading Journal',
}

TWO_FACTOR_RECOVERY_TEXTS = {
    'fr': {
        'subject': 'Récupération 2FA — K&C Trading Journal',
        'title': 'Récupération de la double authentification',
        'intro': 'Une demande de désactivation du 2FA a été faite pour votre compte.',
        'timing': (
            'Le lien de confirmation ne sera utilisable qu’après une heure, '
            'et jusqu’à deux heures après cette demande.'
        ),
        'confirm_button': 'Désactiver le 2FA',
        'cancel_intro': 'Si vous n’êtes pas à l’origine de cette demande, annulez-la immédiatement :',
        'cancel_button': 'Annuler la récupération',
        'footer': 'Vous pouvez aussi annuler en vous connectant avec un code 2FA valide.',
        'greeting': 'Bonjour {name},',
        'link_fallback': 'Si le bouton ne fonctionne pas, copiez et collez ce lien dans votre navigateur :',
        'rights': 'Tous droits réservés.',
        'window': 'Disponible à partir de : {usable_from} — Expire à : {expires_at}',
    },
    'en': {
        'subject': '2FA recovery — K&C Trading Journal',
        'title': 'Two-factor authentication recovery',
        'intro': 'A request to disable 2FA was made for your account.',
        'timing': (
            'The confirmation link can only be used after one hour, '
            'and up to two hours after this request.'
        ),
        'confirm_button': 'Disable 2FA',
        'cancel_intro': 'If you did not make this request, cancel it immediately:',
        'cancel_button': 'Cancel recovery',
        'footer': 'You can also cancel by signing in with a valid 2FA code.',
        'greeting': 'Hello {name},',
        'link_fallback': 'If the button does not work, copy and paste this link into your browser:',
        'rights': 'All rights reserved.',
        'window': 'Available from: {usable_from} — Expires at: {expires_at}',
    },
    'es': {
        'subject': 'Recuperación 2FA — K&C Trading Journal',
        'title': 'Recuperación de la doble autenticación',
        'intro': 'Se ha solicitado desactivar el 2FA de tu cuenta.',
        'timing': (
            'El enlace de confirmación solo se podrá usar después de una hora, '
            'y hasta dos horas después de esta solicitud.'
        ),
        'confirm_button': 'Desactivar el 2FA',
        'cancel_intro': 'Si no has solicitado esto, cancélalo inmediatamente:',
        'cancel_button': 'Cancelar la recuperación',
        'footer': 'También puedes cancelar iniciando sesión con un código 2FA válido.',
        'greeting': 'Hola {name},',
        'link_fallback': 'Si el botón no funciona, copia y pega este enlace en tu navegador:',
        'rights': 'Todos los derechos reservados.',
        'window': 'Disponible desde: {usable_from} — Caduca a: {expires_at}',
    },
    'de': {
        'subject': '2FA-Wiederherstellung — K&C Trading Journal',
        'title': 'Wiederherstellung der Zwei-Faktor-Authentifizierung',
        'intro': 'Für Ihr Konto wurde eine Deaktivierung der 2FA angefordert.',
        'timing': (
            'Der Bestätigungslink ist erst nach einer Stunde nutzbar '
            'und bis zu zwei Stunden nach dieser Anfrage.'
        ),
        'confirm_button': '2FA deaktivieren',
        'cancel_intro': 'Wenn Sie diese Anfrage nicht gestellt haben, stornieren Sie sie sofort:',
        'cancel_button': 'Wiederherstellung abbrechen',
        'footer': 'Sie können auch abbrechen, indem Sie sich mit einem gültigen 2FA-Code anmelden.',
        'greeting': 'Hallo {name},',
        'link_fallback': 'Falls die Schaltfläche nicht funktioniert, kopieren Sie diesen Link in Ihren Browser:',
        'rights': 'Alle Rechte vorbehalten.',
        'window': 'Verfügbar ab: {usable_from} — Läuft ab um: {expires_at}',
    },
    'pt': {
        'subject': 'Recuperação 2FA — K&C Trading Journal',
        'title': 'Recuperação da autenticação de dois fatores',
        'intro': 'Foi feito um pedido para desativar o 2FA da sua conta.',
        'timing': (
            'O link de confirmação só poderá ser usado após uma hora, '
            'e até duas horas depois deste pedido.'
        ),
        'confirm_button': 'Desativar o 2FA',
        'cancel_intro': 'Se não fez este pedido, cancele-o imediatamente:',
        'cancel_button': 'Cancelar a recuperação',
        'footer': 'Também pode cancelar iniciando sessão com um código 2FA válido.',
        'greeting': 'Olá {name},',
        'link_fallback': 'Se o botão não funcionar, copie e cole este link no seu navegador:',
        'rights': 'Todos os direitos reservados.',
        'window': 'Disponível a partir de: {usable_from} — Expira às: {expires_at}',
    },
}


def normalize_client_ip(ip: Optional[str]) -> Optional[str]:
    """
    Nettoie une IP client pour LoginHistory / audit.
    Retourne None si la valeur est absente ou non parsable (évite un échec d'insert).
    """
    if not ip:
        return None

    ip_value = str(ip).strip()
    if not ip_value or ip_value.lower() in {'(null)', 'null', 'none', 'unknown'}:
        return None

    # IPv4 accompagné d'un port (ex: "192.168.0.1:12345")
    if ':' in ip_value and ip_value.count(':') == 1 and ip_value.split(':')[0].count('.') == 3:
        ip_value = ip_value.split(':')[0]

    try:
        return str(ipaddress.ip_address(ip_value))
    except ValueError:
        logger.warning('Adresse IP invalide ignorée: %s', ip_value)
        return None


def client_ip_from_request(request) -> Optional[str]:
    """IP client depuis X-Forwarded-For (premier hop) ou REMOTE_ADDR, normalisée."""
    xff = request.META.get('HTTP_X_FORWARDED_FOR')
    if xff:
        return normalize_client_ip(xff.split(',')[0].strip())
    return normalize_client_ip(request.META.get('REMOTE_ADDR'))


_GENERIC_PASSWORD_RESET_MESSAGE = (
    'Si un compte existe pour cette adresse, un email de réinitialisation a été envoyé.'
)


def get_password_reset_generic_message() -> str:
    return _GENERIC_PASSWORD_RESET_MESSAGE


def send_activation_email(user: User, activation_token: EmailActivationToken, language: str = None) -> bool:
    """Envoie l'email d'activation. `language` doit déjà être résolue (contenu fr/en/es/de/pt)."""
    try:
        language = to_email_content_language(language)
        activation_url = with_lang_query(
            f"{frontend_base_url()}/activate-account/{activation_token.token}/",
            language,
        )
        context = {'user': user, 'activation_url': activation_url}
        template_path = email_template_path('activation_email.html', language)
        subject = ACTIVATION_SUBJECTS[language]
        html_content = render_email(template_path, context)
        send_branded_html_email(
            subject=subject,
            text_content=strip_tags(html_content),
            html_content=html_content,
            to=user.email,
        )
        logger.info("Email d'activation envoyé à %s (langue: %s)", user.email, language)
        return True
    except Exception as e:
        logger.error("Erreur envoi email d'activation à %s: %s", user.email, e)
        return False


def create_activation_token(user: User) -> EmailActivationToken:
    """
    Crée ou récupère un token d'activation pour un utilisateur
    
    Args:
        user: L'utilisateur pour qui créer le token
    
    Returns:
        EmailActivationToken: Le token d'activation créé ou récupéré
    """
    # Supprimer les anciens tokens non utilisés pour cet utilisateur
    EmailActivationToken.objects.filter(user=user, is_used=False).delete()
    
    # Créer un nouveau token
    token = EmailActivationToken.objects.create(user=user)
    return token


def create_password_reset_token(user: User) -> PasswordResetToken:
    """Invalide les tokens reset non utilisés puis en crée un nouveau (1 h)."""
    PasswordResetToken.objects.filter(user=user, is_used=False).delete()
    return PasswordResetToken.objects.create(user=user)


def send_password_reset_email(
    user: User,
    reset_token: PasswordResetToken,
    language: str = None,
) -> bool:
    """Envoie l'email de réinitialisation. `language` déjà résolue (contenu fr/en/es/de/pt)."""
    try:
        language = to_email_content_language(language)
        reset_url = with_lang_query(
            f"{frontend_base_url()}/reset-password/{reset_token.token}/",
            language,
        )
        html_content = render_email(
            email_template_path('password_reset_email.html', language),
            {'user': user, 'reset_url': reset_url},
        )
        send_branded_html_email(
            subject=PASSWORD_RESET_SUBJECTS[language],
            text_content=strip_tags(html_content),
            html_content=html_content,
            to=user.email,
        )
        logger.info('Email de réinitialisation envoyé à %s (langue: %s)', user.email, language)
        return True
    except Exception as e:
        logger.error('Erreur envoi email réinitialisation à %s: %s', user.email, e)
        return False


def send_two_factor_recovery_email(user: User, recovery, language: str = None) -> bool:
    """E-mail d'alerte + liens confirmer / annuler pour la récupération 2FA."""
    try:
        language = to_email_content_language(
            language
            or resolve_email_language(user=user, authenticated=True)
        )
        texts = TWO_FACTOR_RECOVERY_TEXTS[language]
        base = frontend_base_url()
        confirm_url = with_lang_query(f"{base}/recover-2fa/{recovery.token}/", language)
        cancel_url = with_lang_query(
            f"{base}/cancel-2fa-recovery/{recovery.cancel_token}/",
            language,
        )
        name = user.first_name or user.username
        html_content = render_email(
            'emails/email_change.html',
            {
                'language': language,
                'title': texts['title'],
                'greeting': texts['greeting'].format(name=name),
                'paragraphs': [
                    texts['intro'],
                    texts['timing'],
                    texts['window'].format(
                        usable_from=recovery.usable_from,
                        expires_at=recovery.expires_at,
                    ),
                    f"{texts['cancel_intro']} {cancel_url}",
                ],
                'action_url': confirm_url,
                'action_label': texts['confirm_button'],
                'link_fallback': texts['link_fallback'],
                'notice': texts['cancel_button'],
                'footer': texts['footer'],
                'rights': texts['rights'],
            },
        )
        send_branded_html_email(
            subject=texts['subject'],
            text_content=strip_tags(html_content),
            html_content=html_content,
            to=user.email,
        )
        logger.info('Email récupération 2FA envoyé à %s (langue: %s)', user.email, language)
        return True
    except Exception as e:
        logger.error('Erreur envoi email récupération 2FA à %s: %s', user.email, e)
        return False
