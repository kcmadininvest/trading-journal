"""
ASGI config for trading_journal_api project.
"""
import os

from channels.routing import ProtocolTypeRouter, URLRouter
from channels.security.websocket import AllowedHostsOriginValidator
from django.core.asgi import get_asgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'trading_journal_api.settings')

django_asgi_app = get_asgi_application()

from integrations.routing import websocket_urlpatterns  # noqa: E402

application = ProtocolTypeRouter(
    {
        'http': django_asgi_app,
        # Auth par cookie : sans contrôle d'Origin, un site tiers pourrait ouvrir le socket (CSWSH).
        'websocket': AllowedHostsOriginValidator(URLRouter(websocket_urlpatterns)),
    }
)
