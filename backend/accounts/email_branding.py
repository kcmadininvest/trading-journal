"""Branding commun des e-mails transactionnels (logo inline CID + URL front)."""
from __future__ import annotations

import logging
from email.mime.image import MIMEImage
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence, Union

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string

logger = logging.getLogger(__name__)

# Même fichier que le header de l'application (frontend/public → build).
DEFAULT_LOGO_FILENAME = 'logo-simplifie-transparent-1024.png'
DEFAULT_LOGO_PATH = f'/{DEFAULT_LOGO_FILENAME}'
LOGO_CID = 'app-logo'


def frontend_base_url() -> str:
    return getattr(settings, 'FRONTEND_URL', 'http://localhost:3000').rstrip('/')


def resolve_logo_filesystem_path() -> Optional[Path]:
    """Cherche le PNG du logo côté dépôt (build puis public)."""
    filename = getattr(settings, 'EMAIL_LOGO_FILENAME', DEFAULT_LOGO_FILENAME)
    base = Path(settings.BASE_DIR)
    for candidate in (
        base.parent / 'frontend' / 'build' / filename,
        base.parent / 'frontend' / 'public' / filename,
        base / 'static' / filename,
    ):
        if candidate.is_file():
            return candidate
    return None


def email_branding_context() -> dict[str, str]:
    base = frontend_base_url()
    logo_path = getattr(settings, 'EMAIL_LOGO_PATH', DEFAULT_LOGO_PATH)
    if not str(logo_path).startswith('/'):
        logo_path = f'/{logo_path}'
    # CID : visible même si FRONTEND_URL n'est pas joignable depuis la boîte mail.
    return {
        'frontend_url': base,
        'logo_url': f'cid:{LOGO_CID}',
        'logo_url_http': f'{base}{logo_path}',
        'app_name': 'K&C Trading Journal',
    }


def render_email(template_path: str, context: Mapping[str, Any] | None = None) -> str:
    """render_to_string avec le contexte branding (logo_url CID, etc.)."""
    merged = {**email_branding_context(), **(context or {})}
    return render_to_string(template_path, merged)


def attach_email_logo(msg: EmailMultiAlternatives) -> bool:
    """Attache le logo en inline (multipart/related) pour les clients mail."""
    path = resolve_logo_filesystem_path()
    if path is None:
        logger.warning('Logo e-mail introuvable (%s)', DEFAULT_LOGO_FILENAME)
        return False
    try:
        with path.open('rb') as handle:
            image = MIMEImage(handle.read(), _subtype='png')
        image.add_header('Content-ID', f'<{LOGO_CID}>')
        image.add_header('Content-Disposition', 'inline', filename=path.name)
        msg.attach(image)
        msg.mixed_subtype = 'related'
        return True
    except OSError as exc:
        logger.warning('Impossible d\'attacher le logo e-mail: %s', exc)
        return False


def send_branded_html_email(
    *,
    subject: str,
    text_content: str,
    html_content: str,
    to: Union[str, Sequence[str]],
    from_email: Optional[str] = None,
) -> None:
    """Envoie un HTML avec logo inline ; à utiliser pour tous les mails du projet."""
    recipients = [to] if isinstance(to, str) else list(to)
    msg = EmailMultiAlternatives(
        subject,
        text_content,
        from_email or settings.DEFAULT_FROM_EMAIL,
        recipients,
    )
    msg.attach_alternative(html_content, 'text/html')
    attach_email_logo(msg)
    msg.send()
