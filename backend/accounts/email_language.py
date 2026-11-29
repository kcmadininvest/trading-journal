"""
Résolution de la langue des e-mails transactionnels.

Règle :
1. `language` explicite (requête) si langue UI connue
2. Connecté → préférences utilisateur
3. Hors connexion → Accept-Language
4. Sinon → en
5. Contenu e-mail : uniquement fr/en/es/de/pt ; le reste → en
"""
from __future__ import annotations

from typing import Any, Optional

# Langues pour lesquelles un contenu e-mail dédié existe (ou doit exister).
EMAIL_CONTENT_LANGS = frozenset({'fr', 'en', 'es', 'de', 'pt'})
DEFAULT_EMAIL_LANG = 'en'

# Langues UI reconnues pour parser Accept-Language / body.language
# (avant normalisation vers EMAIL_CONTENT_LANGS).
UI_LANGS = frozenset({'fr', 'en', 'es', 'de', 'it', 'pt', 'ja', 'ko', 'zh'})


def normalize_lang_code(raw: Optional[str]) -> Optional[str]:
    if not raw or not isinstance(raw, str):
        return None
    code = raw.strip().lower().replace('_', '-')
    if not code:
        return None
    primary = code.split(',')[0].split(';')[0].strip().split('-')[0]
    return primary or None


def to_email_content_language(language: Optional[str]) -> str:
    """Ramène une langue UI/navigateur vers une langue de contenu e-mail."""
    code = normalize_lang_code(language)
    if code in EMAIL_CONTENT_LANGS:
        return code
    return DEFAULT_EMAIL_LANG


def language_from_request(request) -> Optional[str]:
    """Extrait une langue UI depuis le body ou Accept-Language (sans fallback contenu)."""
    if request is None:
        return None
    data = getattr(request, 'data', None)
    if data is not None:
        try:
            explicit = data.get('language')
        except Exception:
            explicit = None
        code = normalize_lang_code(explicit if isinstance(explicit, str) else None)
        if code in UI_LANGS:
            return code

    meta = getattr(request, 'META', None) or {}
    headers = getattr(request, 'headers', None)
    accept = None
    if headers is not None:
        try:
            accept = headers.get('Accept-Language')
        except Exception:
            accept = None
    if not accept:
        accept = meta.get('HTTP_ACCEPT_LANGUAGE')
    if not accept:
        return None
    # Prendre la première entrée Accept-Language
    for part in str(accept).split(','):
        code = normalize_lang_code(part)
        if code in UI_LANGS:
            return code
    return None


def language_from_user(user) -> Optional[str]:
    if user is None:
        return None
    try:
        prefs = getattr(user, 'preferences', None)
        if prefs is not None and getattr(prefs, 'language', None):
            code = normalize_lang_code(prefs.language)
            if code in UI_LANGS:
                return code
    except Exception:
        return None
    return None


def resolve_email_language(
    *,
    request=None,
    user=None,
    explicit: Optional[str] = None,
    authenticated: Optional[bool] = None,
) -> str:
    """
    Résout la langue de contenu pour un e-mail.

    - authenticated=True  → préférence user (puis request / en)
    - authenticated=False → navigateur / explicit (ignore la préférence)
    - authenticated=None  → True si request.user.is_authenticated, sinon False
    """
    if authenticated is None and request is not None:
        req_user = getattr(request, 'user', None)
        authenticated = bool(getattr(req_user, 'is_authenticated', False))

    candidates: list[Optional[str]] = []
    explicit_code = normalize_lang_code(explicit)
    if explicit_code in UI_LANGS:
        candidates.append(explicit_code)

    if authenticated:
        candidates.append(language_from_user(user))
        # Request language en secours seulement si pas de préférence
        candidates.append(language_from_request(request))
    else:
        candidates.append(language_from_request(request))
        # Ne pas utiliser la préférence hors connexion

    for candidate in candidates:
        if candidate:
            return to_email_content_language(candidate)
    return DEFAULT_EMAIL_LANG


def email_template_path(template_name: str, language: str) -> str:
    """
    Chemin de gabarit : fr à la racine emails/, autres dans emails/<lang>/.
    template_name ex. 'password_reset_email.html'
    """
    lang = to_email_content_language(language)
    if lang == 'fr':
        return f'emails/{template_name}'
    return f'emails/{lang}/{template_name}'


def with_lang_query(url: str, language: Optional[str] = None) -> str:
    """
    Ajoute `lang=` à une URL front pour aligner la page hors session
    sur la langue du contenu e-mail (prioritaire côté i18n).
    """
    if not url:
        return url
    lang = to_email_content_language(language)
    # Déjà présent : ne pas dupliquer.
    if 'lang=' in url.split('#', 1)[0]:
        return url
    fragment = ''
    base = url
    if '#' in url:
        base, fragment = url.split('#', 1)
        fragment = f'#{fragment}'
    sep = '&' if '?' in base else '?'
    return f'{base}{sep}lang={lang}{fragment}'
