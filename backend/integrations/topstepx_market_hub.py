"""Client SignalR Market Hub TopStepX pour les quotes temps réel."""
from __future__ import annotations

import logging
import threading
import time
from typing import Any, Callable
from urllib.error import HTTPError
from urllib.parse import urlencode

from django.conf import settings

from integrations.market_quotes_config import ResolvedMarketContract
from integrations.market_quotes_service import (
    build_empty_snapshot,
    get_quotes_credentials_env,
    get_user_quotes_integration,
    load_snapshot,
    normalize_gateway_quote,
    save_snapshot,
    update_quote_in_snapshot,
    user_has_quotes_credentials,
)
from integrations.signalrcore_patches import apply_signalrcore_patches, set_hub_close_message_callback, set_rate_limited_callback
from integrations.topstepx_client import TopStepXApiClient, TopStepXApiError
from integrations.topstepx_auth import get_valid_session_token
from integrations.services import apply_test_result

logger = logging.getLogger(__name__)

QuoteHandler = Callable[[dict[str, Any]], None]
TokenFactory = Callable[[], str]


def extract_gateway_quote_payload(*args: Any) -> tuple[dict[str, Any] | None, str | None]:
    """Extrait le dict quote depuis les arguments SignalR TopStepX.

    Formats observés :
    - (dict,) — payload seul
    - ([contract_id, dict],) — format actuel du hub Market
    - (contract_id, dict) — variante deux arguments
    """
    contract_id_hint: str | None = None
    if len(args) == 1:
        first = args[0]
        if isinstance(first, dict):
            return first, None
        if isinstance(first, (list, tuple)) and len(first) >= 2:
            if isinstance(first[0], str):
                contract_id_hint = first[0]
            if isinstance(first[1], dict):
                return first[1], contract_id_hint
    if len(args) >= 2:
        if isinstance(args[0], str):
            contract_id_hint = args[0]
        if isinstance(args[1], dict):
            return args[1], contract_id_hint
        if isinstance(args[0], dict):
            return args[0], None
    return None, None


MARKET_DATA_SESSION_REPLACED = 4
_CONNECTION_LIMIT_BACKOFF_SECONDS = 120
_MARKET_DATA_REPLACE_RECONNECT_SECONDS = 1


def _compact_signal_text(value: str) -> str:
    return value.lower().replace('_', '').replace(' ', '')


def _named_signal(value: str, *needles: str) -> bool:
    compact = _compact_signal_text(value)
    return any(needle in compact for needle in needles)


def is_market_data_replaced_signal(value: Any) -> bool:
    """Vrai si le hub signale GatewayMarketDataReplaced / MarketDataSessionReplaced = 4."""
    if isinstance(value, bool) or value is None:
        return False
    if isinstance(value, int):
        return value == MARKET_DATA_SESSION_REPLACED
    if isinstance(value, str):
        if value.strip() == str(MARKET_DATA_SESSION_REPLACED):
            return True
        return _named_signal(
            value,
            'marketdatasessionreplaced',
            'gatewaymarketdatareplaced',
        )
    if isinstance(value, dict):
        code = value.get('errorCode', value.get('error_code'))
        if code == MARKET_DATA_SESSION_REPLACED or code == str(MARKET_DATA_SESSION_REPLACED):
            return True
        blob = ' '.join(
            str(value.get(key) or '')
            for key in ('error', 'errorMessage', 'message', 'name')
        )
        return _named_signal(
            blob,
            'marketdatasessionreplaced',
            'gatewaymarketdatareplaced',
        )
    result = getattr(value, 'result', None)
    error = getattr(value, 'error', None)
    if isinstance(result, (int, str, dict)) and is_market_data_replaced_signal(result):
        return True
    if isinstance(error, (int, str, dict)) and is_market_data_replaced_signal(error):
        return True
    return False


def is_gateway_logout_signal(value: Any) -> bool:
    """Vrai si le hub signale GatewayLogout (session révoquée)."""
    if value is None or isinstance(value, (bool, int, float)):
        return False
    if isinstance(value, str):
        return _named_signal(value, 'gatewaylogout')
    if isinstance(value, dict):
        blob = ' '.join(
            str(value.get(key) or '')
            for key in ('error', 'errorMessage', 'message', 'reason')
        )
        return _named_signal(blob, 'gatewaylogout')
    error = getattr(value, 'error', None)
    if isinstance(error, (str, dict)) and is_gateway_logout_signal(error):
        return True
    return False


def is_connection_limit_error(exc: BaseException) -> bool:
    """HTTP 429 : plafond de connexions Market Hub ouvertes pour l'utilisateur."""
    if getattr(exc, 'code', None) == 429:
        return True
    text = str(exc)
    if '429' not in text:
        return False
    lowered = text.lower()
    return (
        'too many requests' in lowered
        or 'http/1.1 429' in lowered
        or 'http 429' in lowered
    )


class TopStepXMarketHubRunner:
    """Maintient une connexion Market Hub et met à jour le cache des quotes."""

    def __init__(
        self,
        *,
        user_id: int,
        auth_token: str,
        contracts: list[ResolvedMarketContract],
        hub_url: str | None = None,
        token_factory: TokenFactory | None = None,
        on_connected: Callable[[], None] | None = None,
        on_disconnected: Callable[[], None] | None = None,
    ) -> None:
        self.user_id = user_id
        self.auth_token = auth_token
        self._token_factory = token_factory
        self.contracts = contracts
        self.hub_url = hub_url or getattr(
            settings,
            'TOPSTEPX_RTC_MARKET_HUB_URL',
            'https://rtc.topstepx.com/hubs/market',
        )
        self.on_connected = on_connected
        self.on_disconnected = on_disconnected
        self._hub: Any = None
        self._stop_event = threading.Event()
        self._contract_by_id: dict[str, ResolvedMarketContract] = {
            c.contract_id: c for c in contracts
        }
        self._symbol_to_key: dict[str, str] = {
            c.symbol_id.upper(): c.key for c in contracts
        }
        self._rate_limit_count = 0
        self._reconnect_attempt = 0
        self._subscribe_timer: threading.Timer | None = None
        self._connected_event = threading.Event()
        self._wakeup = threading.Event()
        self._connected_at: float | None = None
        self._signal_lock = threading.Lock()
        self._accept_market_replace = True
        self._market_data_replaced = False
        self._session_revoked = False

    def _resolve_access_token(self) -> str:
        """Réutilise le jeton de la session en cours.

        GatewayMarketDataReplaced ne réauthentifie pas. Un jeton absent
        (cycle neuf) passe par token_factory. GatewayLogout vide le jeton
        et sort du cycle pour forcer un loginKey avant toute reconnexion.
        """
        if self.auth_token:
            return self.auth_token
        if self._token_factory is not None:
            self.auth_token = self._token_factory()
            return self.auth_token
        return self.auth_token

    def _mark_integration_connected(self) -> None:
        from django.contrib.auth import get_user_model

        from integrations.market_quotes_service import get_user_quotes_integration

        try:
            user = get_user_model().objects.get(id=self.user_id)
        except get_user_model().DoesNotExist:
            return
        integration = get_user_quotes_integration(user)
        if integration is not None and not integration.is_connected:
            apply_test_result(integration, True)

    def _hub_url_with_access_token(self, token: str) -> str:
        """URL conforme à la doc ProjectX : token JWT en query string."""
        base = self.hub_url.split('?')[0].rstrip('/')
        return f'{base}?{urlencode({"access_token": token})}'

    def _subscribe_delay_seconds(self) -> float:
        delay_ms = int(getattr(settings, 'MARKET_QUOTES_HUB_SUBSCRIBE_DELAY_MS', 0))
        return max(0.0, delay_ms / 1000.0)

    def _subscribe_after_open(self) -> None:
        """Subscribe dès on_open (handshake terminé). Doc ProjectX : invoke immédiat."""
        if self._stop_event.is_set() or not self._hub_is_connected():
            return
        self._subscribe_all_contracts()
        snapshot = load_snapshot_with_connected(self.user_id, True)
        save_snapshot(snapshot, self.user_id)

    def _schedule_subscribe_after_open(self) -> None:
        """Subscribe après on_open ; délai 0 par défaut (TopStep ferme les connexions inactives)."""
        self._cancel_subscribe_timer()
        delay = self._subscribe_delay_seconds()
        if delay <= 0:
            self._subscribe_after_open()
            return

        def _run() -> None:
            self._subscribe_timer = None
            self._subscribe_after_open()

        self._subscribe_timer = threading.Timer(delay, _run)
        self._subscribe_timer.daemon = True
        self._subscribe_timer.start()

    def _cancel_subscribe_timer(self) -> None:
        if self._subscribe_timer is not None:
            self._subscribe_timer.cancel()
            self._subscribe_timer = None

    def _hub_is_connected(self) -> bool:
        if self._hub is None:
            return False
        transport = getattr(self._hub, 'transport', None)
        return transport is not None and transport.is_connected()

    def _handshake_timeout_seconds(self) -> float:
        return float(
            getattr(settings, 'MARKET_QUOTES_HUB_HANDSHAKE_TIMEOUT_SECONDS', 30),
        )

    def _wait_for_hub_connection(self) -> bool:
        """Attend le callback on_open (start SignalR est asynchrone)."""
        if self._hub_is_connected():
            return True
        if self._stop_event.is_set():
            return False
        deadline = time.monotonic() + self._handshake_timeout_seconds()
        while not self._stop_event.is_set():
            if self._hub_is_connected() or self._connected_event.is_set():
                return True
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return False
            self._wakeup.wait(min(0.25, remaining))
            self._wakeup.clear()
        return self._hub_is_connected()

    def _subscribe_interval_seconds(self) -> float:
        interval_ms = int(getattr(settings, 'MARKET_QUOTES_HUB_SUBSCRIBE_INTERVAL_MS', 50))
        return max(0.0, interval_ms / 1000.0)

    def _on_subscribe_completion(self, completion: Any, *, contract_id: str) -> None:
        if is_gateway_logout_signal(completion):
            self._mark_session_revoked()
            return
        if is_market_data_replaced_signal(completion):
            logger.warning(
                'SubscribeContractQuotes MarketDataSessionReplaced user_id=%s contract=%s',
                self.user_id,
                contract_id,
            )
            self._mark_market_data_replaced()
            return
        error_text = getattr(completion, 'error', None)
        if error_text:
            logger.warning(
                'SubscribeContractQuotes erreur user_id=%s contract=%s: %s',
                self.user_id,
                contract_id,
                error_text,
            )

    def _subscribe_all_contracts(self) -> None:
        if not self._hub_is_connected():
            return
        interval = self._subscribe_interval_seconds()
        for index, contract in enumerate(self.contracts):
            if (
                self._stop_event.is_set()
                or self._market_data_replaced
                or self._session_revoked
            ):
                return
            if index > 0 and interval > 0:
                time.sleep(interval)
            try:
                self._hub.send(
                    'SubscribeContractQuotes',
                    [contract.contract_id],
                    on_invocation=lambda completion, cid=contract.contract_id: (
                        self._on_subscribe_completion(completion, contract_id=cid)
                    ),
                )
                logger.info(
                    'SubscribeContractQuotes %s user_id=%s',
                    contract.contract_id,
                    self.user_id,
                )
            except Exception:
                logger.exception(
                    'Échec subscribe %s user_id=%s',
                    contract.contract_id,
                    self.user_id,
                )

    def _mark_market_data_replaced(self) -> None:
        """Autre session API : le flux s'arrête, la session reste ouverte."""
        with self._signal_lock:
            if not self._accept_market_replace or self._session_revoked:
                return
            first = not self._market_data_replaced
            self._market_data_replaced = True
        if first:
            logger.warning(
                'Market Hub GatewayMarketDataReplaced user_id=%s — '
                'session conservée, nouvelle connexion Market Hub',
                self.user_id,
            )
        self._wakeup.set()

    def _take_market_data_replaced(self) -> bool:
        """Consomme le signal de la connexion courante et ignore les suivants."""
        with self._signal_lock:
            self._accept_market_replace = False
            replaced = self._market_data_replaced
            self._market_data_replaced = False
            return replaced

    def _mark_session_revoked(self) -> None:
        """GatewayLogout : ne plus réutiliser ce jeton."""
        if not self._session_revoked:
            logger.warning(
                'Market Hub GatewayLogout user_id=%s — '
                'session révoquée, réauthentification requise',
                self.user_id,
            )
        self._session_revoked = True
        self.auth_token = ''
        self._wakeup.set()

    def _on_market_data_replaced(self, *_args: Any) -> None:
        self._mark_market_data_replaced()

    def _on_gateway_logout(self, *_args: Any) -> None:
        self._mark_session_revoked()

    def _on_hub_error(self, error: Any) -> None:
        invocation_id = getattr(error, 'invocation_id', None)
        error_text = getattr(error, 'error', None)
        if not error_text:
            error_text = str(error) if error else ''
        if is_gateway_logout_signal(error) or is_gateway_logout_signal(error_text):
            self._mark_session_revoked()
            return
        if is_market_data_replaced_signal(error) or is_market_data_replaced_signal(error_text):
            self._mark_market_data_replaced()
            return
        if error_text:
            logger.warning(
                'Market Hub erreur SignalR user_id=%s invocationId=%s: %s',
                self.user_id,
                invocation_id or '-',
                error_text,
            )

    def _on_rate_limited(self) -> None:
        self._rate_limit_count += 1
        logger.warning(
            'Market Hub TopStepX rate limited (429) user_id=%s tentative=%s',
            self.user_id,
            self._rate_limit_count,
        )
        self._wakeup.set()
        if self._rate_limit_count >= 3:
            logger.warning(
                'Market Hub TopStepX arrêt après rate limit répété user_id=%s',
                self.user_id,
            )
            self._stop_event.set()

    def _on_server_close_message(
        self,
        error_text: str | None,
        allow_reconnect: bool | None,
    ) -> None:
        if is_gateway_logout_signal(error_text):
            self._mark_session_revoked()
        elif is_market_data_replaced_signal(error_text):
            self._mark_market_data_replaced()
        logger.warning(
            'Market Hub CloseMessage TopStep user_id=%s error=%s allowReconnect=%s',
            self.user_id,
            error_text or '(aucune)',
            allow_reconnect,
        )

    def _build_hub(self) -> Any:
        apply_signalrcore_patches()
        set_rate_limited_callback(self._on_rate_limited)
        set_hub_close_message_callback(self._on_server_close_message)
        from signalrcore.hub_connection_builder import HubConnectionBuilder
        from signalrcore.types import HttpTransportType

        token = self._resolve_access_token()
        hub_url = self._hub_url_with_access_token(token)

        # Doc ProjectX : token JWT uniquement en query string (pas de header Authorization
        # sur le WebSocket — access_token_factory activerait AuthHubConnection).
        hub = (
            HubConnectionBuilder()
            .with_url(
                hub_url,
                options={
                    'verify_ssl': True,
                    'skip_negotiation': True,
                    'transport': HttpTransportType.web_sockets,
                },
            )
            .configure_logging(logging.WARNING)
            .build()
        )
        hub.on('GatewayQuote', self._on_gateway_quote)
        hub.on('GatewayMarketDataReplaced', self._on_market_data_replaced)
        hub.on('GatewayLogout', self._on_gateway_logout)
        hub.on_open(self._on_open)
        hub.on_close(self._on_close)
        hub.on_error(self._on_hub_error)
        hub.on_reconnect(self._on_reconnect)
        return hub

    def _on_reconnect(self) -> None:
        logger.info('Market Hub TopStepX reconnecté user_id=%s, re-subscribe', self.user_id)
        self._subscribe_all_contracts()

    def _resolve_contract_for_quote(
        self,
        payload: dict[str, Any],
        *,
        contract_id_hint: str | None = None,
    ) -> ResolvedMarketContract | None:
        symbol = str(payload.get('symbol') or payload.get('symbolId') or '').upper()
        contract_id = str(
            payload.get('contractId') or payload.get('contract') or contract_id_hint or ''
        )
        if contract_id and contract_id in self._contract_by_id:
            return self._contract_by_id[contract_id]
        if symbol and symbol in self._symbol_to_key:
            key = self._symbol_to_key[symbol]
            for contract in self.contracts:
                if contract.key == key:
                    return contract
        return None

    def _on_gateway_quote(self, *args: Any) -> None:
        payload, contract_id_hint = extract_gateway_quote_payload(*args)
        if not payload:
            return

        contract = self._resolve_contract_for_quote(payload, contract_id_hint=contract_id_hint)
        if contract is None:
            return

        quote = normalize_gateway_quote(
            payload,
            instrument_key=contract.key,
            contract_id=contract.contract_id,
            label=contract.label,
            tick_size=contract.tick_size,
        )
        update_quote_in_snapshot(quote, self.user_id)

    def _on_open(self) -> None:
        with self._signal_lock:
            # Jette un signal arrivé pendant la fermeture de la connexion précédente.
            self._market_data_replaced = False
            self._accept_market_replace = True
        self._connected_at = time.monotonic()
        logger.info('Market Hub TopStepX connecté user_id=%s', self.user_id)
        self._connected_event.set()
        self._wakeup.set()
        self._rate_limit_count = 0
        self._reconnect_attempt = 0
        self._mark_integration_connected()
        self._schedule_subscribe_after_open()
        if self.on_connected:
            self.on_connected()

    def _on_close(self) -> None:
        duration_ms: int | None = None
        if self._connected_at is not None:
            duration_ms = int((time.monotonic() - self._connected_at) * 1000)
        self._connected_at = None
        logger.warning(
            'Market Hub TopStepX déconnecté user_id=%s%s',
            self.user_id,
            f' après {duration_ms}ms' if duration_ms is not None else '',
        )
        if duration_ms is not None and duration_ms < 2000:
            logger.warning(
                'Market Hub session courte user_id=%s — vérifiez qu’un seul worker '
                'market-quotes tourne et fermez les connexions Market Hub inutilisées '
                '(plafond par utilisateur, HTTP 429).',
                self.user_id,
            )
        self._connected_event.clear()
        self._cancel_subscribe_timer()
        if self.on_disconnected:
            self.on_disconnected()

    def _reconnect_delay_seconds(self) -> int:
        intervals = getattr(
            settings,
            'MARKET_QUOTES_HUB_RECONNECT_INTERVALS',
            [30, 60, 120, 300, 600],
        )
        if not intervals:
            return 30
        index = min(self._reconnect_attempt, len(intervals) - 1)
        return int(intervals[index])

    def _force_close_socket(self, hub: Any) -> None:
        """Ferme le socket même si le handshake a échoué (close() signalrcore no-op)."""
        transport = getattr(hub, 'transport', None)
        client = getattr(transport, '_client', None) if transport is not None else None
        if client is None:
            return
        sock = getattr(client, 'sock', None)
        if sock is None:
            return
        try:
            sock.close()
        except Exception:
            logger.exception(
                'Fermeture socket Market Hub user_id=%s',
                self.user_id,
            )
        client.sock = None

    def _dispose_hub(self) -> None:
        self._cancel_subscribe_timer()
        with self._signal_lock:
            self._accept_market_replace = False
        hub = self._hub
        if hub is None:
            return
        self._hub = None
        try:
            for contract in self.contracts:
                try:
                    hub.send('UnsubscribeContractQuotes', [contract.contract_id])
                except Exception:
                    pass
            hub.stop()
        except Exception:
            logger.exception('Erreur fermeture Market Hub user_id=%s', self.user_id)
        finally:
            self._force_close_socket(hub)

    def _raise_hub_start_error(self, exc: Exception) -> None:
        if isinstance(exc, TopStepXApiError):
            raise exc
        message = str(exc)
        if (isinstance(exc, HTTPError) and exc.code == 401) or (
            not isinstance(exc, HTTPError) and '401' in message
        ):
            logger.warning(
                'Market Hub handshake 401 user_id=%s',
                self.user_id,
            )
            raise TopStepXApiError(
                'Session TopStep expirée ou invalide (Market Hub).',
                error_code='session_expired',
            ) from exc
        if is_connection_limit_error(exc):
            logger.warning(
                'Market Hub limite de connexions (429) user_id=%s',
                self.user_id,
            )
            raise TopStepXApiError(
                'Limite de connexions Market Hub atteinte (HTTP 429).',
                error_code='market_hub_rate_limited',
            ) from exc
        if isinstance(exc, HTTPError):
            raise TopStepXApiError(
                f'Connexion Market Hub TopStepX impossible (HTTP {exc.code}).',
                error_code='market_hub_start_failed',
            ) from exc
        raise exc

    def _start_hub_once(self) -> None:
        self._connected_event.clear()
        self._hub = self._build_hub()
        try:
            started = self._hub.start()
        except Exception as exc:
            self._dispose_hub()
            self._raise_hub_start_error(exc)
        if not started:
            logger.warning('Market Hub TopStepX start() a échoué user_id=%s', self.user_id)
            self._dispose_hub()
            raise TopStepXApiError(
                'Connexion Market Hub TopStepX impossible.',
                error_code='market_hub_start_failed',
            )

    def start(self) -> None:
        existing = load_snapshot(self.user_id)
        has_prices = any(
            q.get('last_price_display') for q in (existing.get('quotes') or [])
        )
        if has_prices:
            initial = existing
            initial['connected'] = False
            initial['message'] = 'connecting'
        else:
            initial = build_empty_snapshot(connected=False, message='connecting')
        for contract in self.contracts:
            for row in initial['quotes']:
                if row['key'] == contract.key:
                    row['contract_id'] = contract.contract_id
                    row['label'] = contract.label
        save_snapshot(initial, self.user_id)

        while not self._stop_event.is_set():
            if self._session_revoked:
                self._dispose_hub()
                raise TopStepXApiError(
                    'Session TopStep révoquée (GatewayLogout).',
                    error_code='session_expired',
                )
            try:
                self._start_hub_once()
            except TopStepXApiError as exc:
                if exc.error_code != 'market_hub_rate_limited':
                    raise
                self._on_rate_limited()
                if self._stop_event.is_set() or self._wait_before_reconnect(
                    minimum=_CONNECTION_LIMIT_BACKOFF_SECONDS,
                ):
                    break
                continue
            if not self._wait_for_hub_connection():
                if self._stop_event.is_set():
                    break
                logger.warning(
                    'Market Hub handshake timeout user_id=%s (pas de connexion en %ss)',
                    self.user_id,
                    self._handshake_timeout_seconds(),
                )
            else:
                while (
                    not self._stop_event.is_set()
                    and not self._market_data_replaced
                    and not self._session_revoked
                    and self._hub_is_connected()
                ):
                    self._wakeup.wait(1)
                    self._wakeup.clear()
                if self._stop_event.is_set():
                    break
            if self._session_revoked:
                self._dispose_hub()
                raise TopStepXApiError(
                    'Session TopStep révoquée (GatewayLogout).',
                    error_code='session_expired',
                )
            replaced = self._take_market_data_replaced()
            self._dispose_hub()
            if self._stop_event.is_set():
                break
            if replaced:
                logger.info(
                    'Market Hub nouvelle connexion après remplacement user_id=%s',
                    self.user_id,
                )
                if self._stop_event.wait(_MARKET_DATA_REPLACE_RECONNECT_SECONDS):
                    break
                continue
            if self._wait_before_reconnect():
                break

        self._dispose_hub()

    def _wait_before_reconnect(self, *, minimum: int = 0) -> bool:
        delay = max(self._reconnect_delay_seconds(), minimum)
        self._reconnect_attempt += 1
        logger.info(
            'Market Hub reconnexion user_id=%s dans %ss (tentative %s)',
            self.user_id,
            delay,
            self._reconnect_attempt,
        )
        return self._stop_event.wait(delay)

    def stop(self, *, reason: str = 'unknown') -> None:
        logger.info('Arrêt Market Hub user_id=%s raison=%s', self.user_id, reason)
        set_rate_limited_callback(None)
        set_hub_close_message_callback(None)
        self._stop_event.set()
        self._wakeup.set()
        self._dispose_hub()
        snapshot = load_snapshot(self.user_id)
        snapshot['connected'] = False
        if snapshot.get('message') == 'connecting':
            snapshot['message'] = 'market_quotes_disconnected'
        save_snapshot(snapshot, self.user_id)


def load_snapshot_with_connected(user_id: int, connected: bool) -> dict[str, Any]:
    snapshot = load_snapshot(user_id)
    snapshot['connected'] = connected
    if not connected:
        snapshot['message'] = 'market_quotes_disconnected'
    else:
        snapshot['message'] = None
    return snapshot


def login_quotes_session_for_user(user) -> str:
    integration = get_user_quotes_integration(user)
    if integration is not None:
        return get_valid_session_token(integration)

    if getattr(settings, 'MARKET_QUOTES_ENV_FALLBACK', False):
        creds = get_quotes_credentials_env()
        if creds is None:
            raise TopStepXApiError(
                'Identifiants TopStep manquants.',
                error_code='missing_quotes_credentials',
            )
        username, api_key = creds
        client = TopStepXApiClient()
        auth = client.login_key(username, api_key)
        return auth.token

    raise TopStepXApiError(
        'Configurez TopStep dans Paramètres → Intégrations.',
        error_code='missing_credentials',
    )


def login_quotes_session() -> str:
    """Déprécié : utiliser login_quotes_session_for_user."""
    creds = get_quotes_credentials_env()
    if creds is None:
        raise TopStepXApiError(
            'Identifiants TOPSTEPX_QUOTES manquants.',
            error_code='missing_quotes_credentials',
        )
    username, api_key = creds
    client = TopStepXApiClient()
    auth = client.login_key(username, api_key)
    return auth.token
