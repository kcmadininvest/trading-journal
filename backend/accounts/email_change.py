"""
Changement d'email en deux temps : demande (mot de passe vérifié par la vue),
puis confirmation via un lien envoyé à la nouvelle adresse.
"""
from __future__ import annotations

import logging
import uuid
from typing import Optional

from django.db import transaction
from django.utils import timezone
from django.utils.html import strip_tags

from .email_branding import frontend_base_url, render_email, send_branded_html_email
from .email_language import resolve_email_language, to_email_content_language, with_lang_query
from .jwt_blacklist_cache import safe_blacklist_user_refresh_tokens
from .models import EmailChangeRequest, User

logger = logging.getLogger(__name__)
security_logger = logging.getLogger('security')

TEMPLATE_PATH = 'emails/email_change.html'

_TEXTS = {
    'fr': {
        'confirm_subject': 'Confirmez votre nouvelle adresse email — K&C Trading Journal',
        'confirm_title': 'Confirmez votre nouvelle adresse email',
        'confirm_intro': (
            'Une demande de changement d’adresse email a été faite pour votre compte '
            'K&C Trading Journal. Cliquez sur le bouton ci-dessous pour confirmer que '
            'cette adresse vous appartient :'
        ),
        'confirm_button': 'Confirmer cette adresse',
        'confirm_validity': (
            'Ce lien est valide pendant 24 heures. Tant qu’il n’est pas utilisé, '
            'l’adresse actuelle du compte reste inchangée.'
        ),
        'confirm_footer': (
            'Si vous n’êtes pas à l’origine de cette demande, ignorez cet email : '
            'aucune modification ne sera faite.'
        ),
        'alert_subject': 'Votre adresse email a été modifiée — K&C Trading Journal',
        'alert_title': 'Adresse email modifiée',
        'alert_intro': (
            'L’adresse email de votre compte K&C Trading Journal vient d’être remplacée par {masked}.'
        ),
        'alert_action': (
            'Si vous n’êtes pas à l’origine de ce changement, votre compte est peut-être '
            'compromis : contactez immédiatement le support en répondant à cet email.'
        ),
        'alert_footer': 'Cet email est envoyé à votre ancienne adresse pour votre sécurité.',
        'greeting': 'Bonjour {name},',
        'link_fallback': (
            'Si le bouton ne fonctionne pas, copiez et collez ce lien dans votre navigateur :'
        ),
        'rights': 'Tous droits réservés.',
    },
    'en': {
        'confirm_subject': 'Confirm your new email address — K&C Trading Journal',
        'confirm_title': 'Confirm your new email address',
        'confirm_intro': (
            'A request to change the email address of your K&C Trading Journal account '
            'was made. Click the button below to confirm this address belongs to you:'
        ),
        'confirm_button': 'Confirm this address',
        'confirm_validity': (
            'This link is valid for 24 hours. Until it is used, your account keeps its '
            'current email address.'
        ),
        'confirm_footer': (
            'If you did not request this change, ignore this email: nothing will be modified.'
        ),
        'alert_subject': 'Your email address was changed — K&C Trading Journal',
        'alert_title': 'Email address changed',
        'alert_intro': (
            'The email address of your K&C Trading Journal account has just been replaced by {masked}.'
        ),
        'alert_action': (
            'If you did not make this change, your account may be compromised: '
            'contact support immediately by replying to this email.'
        ),
        'alert_footer': 'This email is sent to your previous address for your security.',
        'greeting': 'Hello {name},',
        'link_fallback': 'If the button does not work, copy and paste this link into your browser:',
        'rights': 'All rights reserved.',
    },
    'es': {
        'confirm_subject': 'Confirma tu nueva dirección de email — K&C Trading Journal',
        'confirm_title': 'Confirma tu nueva dirección de email',
        'confirm_intro': (
            'Se ha solicitado cambiar la dirección de email de tu cuenta K&C Trading Journal. '
            'Haz clic en el botón de abajo para confirmar que esta dirección te pertenece:'
        ),
        'confirm_button': 'Confirmar esta dirección',
        'confirm_validity': (
            'Este enlace es válido durante 24 horas. Mientras no se utilice, tu cuenta '
            'conserva su dirección actual.'
        ),
        'confirm_footer': (
            'Si no has solicitado este cambio, ignora este email: no se realizará ninguna modificación.'
        ),
        'alert_subject': 'Tu dirección de email ha sido modificada — K&C Trading Journal',
        'alert_title': 'Dirección de email modificada',
        'alert_intro': (
            'La dirección de email de tu cuenta K&C Trading Journal acaba de ser reemplazada por {masked}.'
        ),
        'alert_action': (
            'Si no has realizado este cambio, tu cuenta podría estar comprometida: '
            'contacta inmediatamente con el soporte respondiendo a este email.'
        ),
        'alert_footer': 'Este email se envía a tu dirección anterior por tu seguridad.',
        'greeting': 'Hola {name},',
        'link_fallback': 'Si el botón no funciona, copia y pega este enlace en tu navegador:',
        'rights': 'Todos los derechos reservados.',
    },
    'de': {
        'confirm_subject': 'Bestätigen Sie Ihre neue E-Mail-Adresse — K&C Trading Journal',
        'confirm_title': 'Bestätigen Sie Ihre neue E-Mail-Adresse',
        'confirm_intro': (
            'Für Ihr K&C Trading Journal-Konto wurde eine Änderung der E-Mail-Adresse angefordert. '
            'Klicken Sie auf die Schaltfläche unten, um zu bestätigen, dass diese Adresse Ihnen gehört:'
        ),
        'confirm_button': 'Adresse bestätigen',
        'confirm_validity': (
            'Dieser Link ist 24 Stunden gültig. Solange er nicht verwendet wird, behält Ihr '
            'Konto seine aktuelle Adresse.'
        ),
        'confirm_footer': (
            'Wenn Sie diese Änderung nicht angefordert haben, ignorieren Sie diese E-Mail: '
            'es wird nichts geändert.'
        ),
        'alert_subject': 'Ihre E-Mail-Adresse wurde geändert — K&C Trading Journal',
        'alert_title': 'E-Mail-Adresse geändert',
        'alert_intro': (
            'Die E-Mail-Adresse Ihres K&C Trading Journal-Kontos wurde soeben durch {masked} ersetzt.'
        ),
        'alert_action': (
            'Wenn Sie diese Änderung nicht vorgenommen haben, ist Ihr Konto möglicherweise '
            'kompromittiert: Wenden Sie sich umgehend an den Support, indem Sie auf diese E-Mail antworten.'
        ),
        'alert_footer': 'Diese E-Mail wird zu Ihrer Sicherheit an Ihre bisherige Adresse gesendet.',
        'greeting': 'Hallo {name},',
        'link_fallback': (
            'Falls die Schaltfläche nicht funktioniert, kopieren Sie diesen Link in Ihren Browser:'
        ),
        'rights': 'Alle Rechte vorbehalten.',
    },
    'pt': {
        'confirm_subject': 'Confirme o seu novo endereço de email — K&C Trading Journal',
        'confirm_title': 'Confirme o seu novo endereço de email',
        'confirm_intro': (
            'Foi feito um pedido para alterar o endereço de email da sua conta '
            'K&C Trading Journal. Clique no botão abaixo para confirmar que este '
            'endereço lhe pertence:'
        ),
        'confirm_button': 'Confirmar este endereço',
        'confirm_validity': (
            'Este link é válido durante 24 horas. Enquanto não for usado, '
            'o endereço atual da conta permanece inalterado.'
        ),
        'confirm_footer': (
            'Se não fez este pedido, ignore este email: nenhuma alteração será feita.'
        ),
        'alert_subject': 'O seu endereço de email foi alterado — K&C Trading Journal',
        'alert_title': 'Endereço de email alterado',
        'alert_intro': (
            'O endereço de email da sua conta K&C Trading Journal acabou de ser substituído por {masked}.'
        ),
        'alert_action': (
            'Se não fez esta alteração, a sua conta pode estar comprometida: '
            'contacte imediatamente o suporte respondendo a este email.'
        ),
        'alert_footer': 'Este email é enviado para o seu endereço anterior por segurança.',
        'greeting': 'Olá {name},',
        'link_fallback': 'Se o botão não funcionar, copie e cole este link no seu navegador:',
        'rights': 'Todos os direitos reservados.',
    },
}


def _texts(language: str) -> dict:
    lang = to_email_content_language(language)
    return _TEXTS.get(lang, _TEXTS['en'])


class EmailChangeError(Exception):
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


def mask_email(email: str) -> str:
    local, _, domain = (email or '').partition('@')
    if not domain:
        return '***'
    return f'{local[:1]}***@{domain}'


def _send_html_email(*, to: str, subject: str, context: dict, language: str) -> bool:
    try:
        html_content = render_email(TEMPLATE_PATH, {**context, 'language': language})
        send_branded_html_email(
            subject=subject,
            text_content=strip_tags(html_content),
            html_content=html_content,
            to=to,
        )
        return True
    except Exception as exc:
        logger.error('Envoi email changement d\'adresse impossible: %s', exc)
        return False


def send_email_change_confirmation(user: User, change_request: EmailChangeRequest) -> bool:
    language = resolve_email_language(user=user, authenticated=True)
    texts = _texts(language)
    confirm_url = with_lang_query(
        f'{frontend_base_url()}/confirm-email-change/{change_request.token}/',
        language,
    )
    return _send_html_email(
        to=change_request.new_email,
        subject=texts['confirm_subject'],
        language=language,
        context={
            'title': texts['confirm_title'],
            'greeting': texts['greeting'].format(name=user.first_name or user.username),
            'paragraphs': [texts['confirm_intro']],
            'action_url': confirm_url,
            'action_label': texts['confirm_button'],
            'link_fallback': texts['link_fallback'],
            'notice': texts['confirm_validity'],
            'footer': texts['confirm_footer'],
            'rights': texts['rights'],
        },
    )


def send_email_changed_alert(user: User, old_email: str) -> bool:
    language = resolve_email_language(user=user, authenticated=True)
    texts = _texts(language)
    return _send_html_email(
        to=old_email,
        subject=texts['alert_subject'],
        language=language,
        context={
            'title': texts['alert_title'],
            'greeting': texts['greeting'].format(name=user.first_name or user.username),
            'paragraphs': [
                texts['alert_intro'].format(masked=mask_email(user.email)),
                texts['alert_action'],
            ],
            'footer': texts['alert_footer'],
            'rights': texts['rights'],
        },
    )


def get_pending_email_change(user: User) -> Optional[EmailChangeRequest]:
    return (
        EmailChangeRequest.objects.filter(
            user=user,
            used_at__isnull=True,
            expires_at__gt=timezone.now(),
        )
        .order_by('-created_at')
        .first()
    )


def request_email_change(user: User, new_email: str) -> EmailChangeRequest:
    """Remplace toute demande en attente ; l'email du compte reste inchangé ici."""
    with transaction.atomic():
        EmailChangeRequest.objects.filter(user=user, used_at__isnull=True).delete()
        change_request = EmailChangeRequest.objects.create(user=user, new_email=new_email)
    security_logger.info('Demande de changement d\'email — user_id=%s', user.pk)
    send_email_change_confirmation(user, change_request)
    return change_request


def resend_email_change_confirmation(user: User) -> EmailChangeRequest:
    """
    Renvoie le lien vers la nouvelle adresse pour la demande en attente.
    Régénère le jeton et prolonge la validité (24 h) ; l'ancien lien devient invalide.
    """
    with transaction.atomic():
        change_request = (
            EmailChangeRequest.objects.select_for_update()
            .filter(user=user, used_at__isnull=True, expires_at__gt=timezone.now())
            .order_by('-created_at')
            .first()
        )
        if change_request is None:
            raise EmailChangeError('Aucune demande de changement d\'email en attente.')
        if User.objects.filter(email__iexact=change_request.new_email).exclude(pk=user.pk).exists():
            raise EmailChangeError('Cette adresse email est déjà utilisée par un autre compte.')
        change_request.token = uuid.uuid4()
        change_request.expires_at = timezone.now() + EmailChangeRequest.TTL
        change_request.save(update_fields=['token', 'expires_at'])
    security_logger.info('Renvoi confirmation changement d\'email — user_id=%s', user.pk)
    if not send_email_change_confirmation(user, change_request):
        raise EmailChangeError('Impossible d\'envoyer l\'email de confirmation.')
    return change_request


def confirm_email_change(token, *, exclude_jti: Optional[str] = None) -> User:
    invalid = EmailChangeError('Lien invalide ou expiré.')
    try:
        token_uuid = uuid.UUID(str(token))
    except (TypeError, ValueError, AttributeError):
        raise invalid

    with transaction.atomic():
        change_request = (
            EmailChangeRequest.objects.select_for_update()
            .select_related('user')
            .filter(token=token_uuid, used_at__isnull=True)
            .first()
        )
        if change_request is None or change_request.is_expired():
            raise invalid
        user = change_request.user
        if not user.is_active:
            raise invalid
        if User.objects.filter(email__iexact=change_request.new_email).exclude(pk=user.pk).exists():
            raise EmailChangeError('Cette adresse email est déjà utilisée par un autre compte.')

        old_email = user.email
        user.email = change_request.new_email
        user.save(update_fields=['email'])
        change_request.used_at = timezone.now()
        change_request.save(update_fields=['used_at'])
        EmailChangeRequest.objects.filter(user=user, used_at__isnull=True).delete()
        safe_blacklist_user_refresh_tokens(user, exclude_jti=exclude_jti)
        transaction.on_commit(lambda: send_email_changed_alert(user, old_email))

    security_logger.info('Email du compte modifié après confirmation — user_id=%s', user.pk)
    return user
