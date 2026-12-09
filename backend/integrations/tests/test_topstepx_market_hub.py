"""Tests parsing GatewayQuote SignalR TopStepX."""
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError

from django.test import TestCase, override_settings

from integrations.market_quotes_config import ResolvedMarketContract
from integrations.topstepx_client import TopStepXApiError
from integrations.topstepx_market_hub import (
    TopStepXMarketHubRunner,
    extract_gateway_quote_payload,
    is_connection_limit_error,
    is_gateway_logout_signal,
    is_market_data_replaced_signal,
)


class ExtractGatewayQuotePayloadTests(TestCase):
    def test_dict_only(self) -> None:
        payload = {'lastPrice': 100.0, 'symbol': 'F.US.ENQ'}
        result, hint = extract_gateway_quote_payload(payload)
        self.assertEqual(result, payload)
        self.assertIsNone(hint)

    def test_list_contract_and_dict(self) -> None:
        quote = {'lastPrice': 29977.5, 'symbol': 'F.US.ENQ', 'contract': 'CON.F.US.ENQ.M26'}
        result, hint = extract_gateway_quote_payload(['CON.F.US.ENQ.M26', quote])
        self.assertEqual(result, quote)
        self.assertEqual(hint, 'CON.F.US.ENQ.M26')

    def test_two_positional_args(self) -> None:
        quote = {'bestBid': 1.0, 'contract': 'CON.F.US.EP.M26'}
        result, hint = extract_gateway_quote_payload('CON.F.US.EP.M26', quote)
        self.assertEqual(result, quote)
        self.assertEqual(hint, 'CON.F.US.EP.M26')

    def test_unrecognized_returns_none(self) -> None:
        result, hint = extract_gateway_quote_payload('invalid')
        self.assertIsNone(result)
        self.assertIsNone(hint)


@override_settings(
    CACHES={
        'default': {
            'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
        }
    },
    CHANNEL_LAYERS={'default': {'BACKEND': 'channels.layers.InMemoryChannelLayer'}},
)
class TopStepXMarketHubRunnerQuoteTests(TestCase):
    def _runner(self) -> TopStepXMarketHubRunner:
        contracts = [
            ResolvedMarketContract(
                key='nasdaq',
                label='Nasdaq',
                contract_id='CON.F.US.ENQ.M26',
                symbol_id='F.US.ENQ',
                tick_size=0.25,
                name='NQ',
            ),
        ]
        return TopStepXMarketHubRunner(
            user_id=42,
            auth_token='token',
            contracts=contracts,
        )

    @patch('integrations.topstepx_market_hub.update_quote_in_snapshot')
    def test_on_gateway_quote_list_format_updates_snapshot(self, mock_update) -> None:
        runner = self._runner()
        runner._on_gateway_quote(
            [
                'CON.F.US.ENQ.M26',
                {
                    'symbol': 'F.US.ENQ',
                    'lastPrice': 29977.5,
                    'change': 418.75,
                    'changePercent': 0.0142,
                    'lastUpdated': '2026-05-25T05:52:43.0164386+00:00',
                    'contract': 'CON.F.US.ENQ.M26',
                },
            ],
        )
        mock_update.assert_called_once()
        quote = mock_update.call_args[0][0]
        self.assertEqual(quote['key'], 'nasdaq')
        self.assertEqual(quote['last_price'], 29977.5)
        self.assertAlmostEqual(quote['change_percent'], 1.42, places=2)
        self.assertEqual(mock_update.call_args[0][1], 42)

    @patch('integrations.topstepx_market_hub.save_snapshot')
    @patch('integrations.topstepx_market_hub.load_snapshot')
    def test_start_preserves_existing_prices(self, mock_load, mock_save) -> None:
        mock_load.return_value = {
            'connected': True,
            'message': None,
            'quotes': [
                {
                    'key': 'nasdaq',
                    'label': 'Nasdaq',
                    'contract_id': 'CON.F.US.ENQ.M26',
                    'last_price': 30000.0,
                    'last_price_display': '30000',
                    'change': None,
                    'change_percent': None,
                    'timestamp': None,
                },
            ],
        }
        runner = self._runner()
        with patch.object(runner, '_start_hub_once') as mock_start_once:
            def _start_and_stop() -> None:
                runner._stop_event.set()

            mock_start_once.side_effect = _start_and_stop
            runner.start()
        saved = mock_save.call_args[0][0]
        nasdaq = next(q for q in saved['quotes'] if q['key'] == 'nasdaq')
        self.assertEqual(nasdaq['last_price_display'], '30000')
        self.assertEqual(saved['message'], 'connecting')
        mock_start_once.assert_called_once()

    @patch('integrations.topstepx_market_hub.save_snapshot')
    @patch('integrations.topstepx_market_hub.load_snapshot')
    def test_start_raises_when_hub_start_returns_false(self, mock_load, mock_save) -> None:
        mock_load.return_value = {
            'connected': False,
            'message': None,
            'quotes': [],
        }
        runner = self._runner()
        with patch.object(runner, '_build_hub') as mock_build:
            mock_hub = mock_build.return_value
            mock_hub.start.return_value = False
            with self.assertRaises(TopStepXApiError) as ctx:
                runner.start()
        self.assertEqual(ctx.exception.error_code, 'market_hub_start_failed')

    @patch('integrations.topstepx_market_hub.time.sleep')
    @patch('integrations.topstepx_market_hub.save_snapshot')
    @patch('integrations.topstepx_market_hub.load_snapshot')
    def test_start_reconnects_after_disconnect(self, mock_load, mock_save, mock_sleep) -> None:
        mock_load.return_value = {
            'connected': False,
            'message': None,
            'quotes': [],
        }
        runner = self._runner()
        runner._wakeup.wait = lambda timeout=None: False
        poll_count = {'n': 0}

        def _connected_side_effect() -> bool:
            poll_count['n'] += 1
            if poll_count['n'] > 1:
                runner._stop_event.set()
            return poll_count['n'] == 1

        with patch.object(runner, '_build_hub') as mock_build:
            mock_hub = mock_build.return_value
            mock_hub.start.return_value = True
            with patch.object(runner, '_wait_for_hub_connection', return_value=True):
                with patch.object(runner, '_hub_is_connected', side_effect=_connected_side_effect):
                    runner.start()
        mock_build.assert_called_once()

    @patch('integrations.topstepx_market_hub.time.sleep')
    @patch('integrations.topstepx_market_hub.save_snapshot')
    @patch('integrations.topstepx_market_hub.load_snapshot')
    def test_start_waits_for_handshake_before_dispose(self, mock_load, mock_save, mock_sleep) -> None:
        mock_load.return_value = {
            'connected': False,
            'message': None,
            'quotes': [],
        }
        runner = self._runner()

        def _wait_and_stop() -> bool:
            runner._stop_event.set()
            return True

        with patch.object(runner, '_build_hub') as mock_build:
            mock_hub = mock_build.return_value
            mock_hub.start.return_value = True
            with patch.object(runner, '_wait_for_hub_connection', side_effect=_wait_and_stop) as mock_wait:
                with patch.object(runner, '_hub_is_connected', return_value=False):
                    runner.start()
        mock_wait.assert_called_once()

    @patch('integrations.topstepx_market_hub.save_snapshot')
    @patch('integrations.topstepx_market_hub.load_snapshot')
    def test_start_raises_session_expired_on_negotiate_401(self, mock_load, mock_save) -> None:
        mock_load.return_value = {
            'connected': False,
            'message': None,
            'quotes': [],
        }
        runner = self._runner()
        with patch.object(runner, '_build_hub') as mock_build:
            mock_hub = mock_build.return_value
            mock_hub.start.side_effect = HTTPError(
                'https://rtc.topstepx.com/hubs/market/negotiate',
                401,
                'Unauthorized',
                {},
                None,
            )
            with self.assertRaises(TopStepXApiError) as ctx:
                runner.start()
        self.assertEqual(ctx.exception.error_code, 'session_expired')

    def test_resolve_access_token_reuses_current_session(self) -> None:
        factory = MagicMock(return_value='dynamic')
        runner = TopStepXMarketHubRunner(
            user_id=42,
            auth_token='static',
            contracts=self._runner().contracts,
            token_factory=factory,
        )
        self.assertEqual(runner._resolve_access_token(), 'static')
        factory.assert_not_called()

    def test_resolve_access_token_uses_factory_when_missing(self) -> None:
        factory = MagicMock(return_value='dynamic')
        runner = TopStepXMarketHubRunner(
            user_id=42,
            auth_token='',
            contracts=self._runner().contracts,
            token_factory=factory,
        )
        self.assertEqual(runner._resolve_access_token(), 'dynamic')
        self.assertEqual(runner.auth_token, 'dynamic')

    def test_resolve_access_token_falls_back_to_auth_token(self) -> None:
        runner = self._runner()
        self.assertEqual(runner._resolve_access_token(), 'token')

    def test_market_data_replaced_keeps_token_and_opens_new_connection(self) -> None:
        factory = MagicMock(return_value='fresh-login')
        runner = TopStepXMarketHubRunner(
            user_id=42,
            auth_token='same-session',
            contracts=self._runner().contracts,
            token_factory=factory,
        )
        runner._wakeup.wait = lambda timeout=None: False
        runner._stop_event.wait = lambda timeout=None: runner._stop_event.is_set()
        phase = {'n': 0}

        def _connected() -> bool:
            phase['n'] += 1
            if phase['n'] == 1:
                runner._on_market_data_replaced()
                return True
            runner._stop_event.set()
            return False

        with patch.object(runner, '_build_hub', return_value=MagicMock()) as mock_build:
            mock_build.return_value.start.return_value = True
            with patch.object(runner, '_wait_for_hub_connection', return_value=True):
                with patch.object(runner, '_hub_is_connected', side_effect=_connected):
                    with patch.object(runner, '_dispose_hub') as mock_dispose:
                        runner.start()
        self.assertGreaterEqual(mock_build.call_count, 2)
        self.assertGreaterEqual(mock_dispose.call_count, 1)
        self.assertEqual(runner.auth_token, 'same-session')
        factory.assert_not_called()
        self.assertFalse(runner._session_revoked)

    def test_subscribe_result_4_marks_market_data_replaced(self) -> None:
        runner = self._runner()
        completion = MagicMock()
        completion.error = None
        completion.result = 4
        runner._on_subscribe_completion(completion, contract_id='CON.F.US.ENQ.M26')
        self.assertTrue(runner._market_data_replaced)
        self.assertEqual(runner.auth_token, 'token')
        self.assertFalse(runner._session_revoked)

    def test_gateway_logout_requires_new_authentication(self) -> None:
        factory = MagicMock(return_value='fresh-login')
        runner = TopStepXMarketHubRunner(
            user_id=42,
            auth_token='revoked-token',
            contracts=self._runner().contracts,
            token_factory=factory,
        )
        runner._wakeup.wait = lambda timeout=None: False

        def _connected() -> bool:
            runner._on_gateway_logout()
            return True

        with patch.object(runner, '_build_hub', return_value=MagicMock()) as mock_build:
            mock_build.return_value.start.return_value = True
            with patch.object(runner, '_wait_for_hub_connection', return_value=True):
                with patch.object(runner, '_hub_is_connected', side_effect=_connected):
                    with self.assertRaises(TopStepXApiError) as ctx:
                        runner.start()
        self.assertEqual(ctx.exception.error_code, 'session_expired')
        self.assertEqual(mock_build.call_count, 1)
        self.assertEqual(runner.auth_token, '')
        factory.assert_not_called()

    def test_close_message_gateway_logout_revokes_session(self) -> None:
        runner = self._runner()
        runner._on_server_close_message('GatewayLogout', False)
        self.assertTrue(runner._session_revoked)
        self.assertEqual(runner.auth_token, '')

    @patch('integrations.topstepx_market_hub.save_snapshot')
    @patch('integrations.topstepx_market_hub.load_snapshot')
    def test_connection_limit_closes_hub_and_reuses_token(self, mock_load, mock_save) -> None:
        mock_load.return_value = {'connected': False, 'message': None, 'quotes': []}
        factory = MagicMock(return_value='fresh-login')
        runner = TopStepXMarketHubRunner(
            user_id=42,
            auth_token='same-session',
            contracts=self._runner().contracts,
            token_factory=factory,
        )
        runner._wait_before_reconnect = lambda minimum=0: False
        attempts = {'n': 0}

        def _start_once() -> None:
            attempts['n'] += 1
            runner._hub = MagicMock()
            if attempts['n'] == 1:
                runner._dispose_hub()
                raise TopStepXApiError(
                    'Limite de connexions Market Hub atteinte (HTTP 429).',
                    error_code='market_hub_rate_limited',
                )
            runner._stop_event.set()

        with patch.object(runner, '_start_hub_once', side_effect=_start_once) as mock_start:
            runner.start()
        self.assertGreaterEqual(mock_start.call_count, 2)
        self.assertEqual(runner.auth_token, 'same-session')
        factory.assert_not_called()
        self.assertEqual(runner._rate_limit_count, 1)

    def test_start_hub_once_closes_connection_on_429(self) -> None:
        runner = self._runner()
        hub = MagicMock()
        hub.start.side_effect = Exception(
            'Handshake failed: HTTP/1.1 429 Too Many Requests',
        )
        with patch.object(runner, '_build_hub', return_value=hub):
            with self.assertRaises(TopStepXApiError) as ctx:
                runner._start_hub_once()
        self.assertEqual(ctx.exception.error_code, 'market_hub_rate_limited')
        hub.stop.assert_called_once()
        self.assertIsNone(runner._hub)

    def test_dispose_closes_socket_after_failed_handshake(self) -> None:
        runner = self._runner()
        sock = MagicMock()
        client = MagicMock()
        client.sock = sock
        hub = MagicMock()
        hub.transport._client = client
        runner._hub = hub
        runner._dispose_hub()
        hub.stop.assert_called_once()
        sock.close.assert_called_once()
        self.assertIsNone(runner._hub)

    @patch('integrations.topstepx_market_hub.save_snapshot')
    @patch('integrations.topstepx_market_hub.load_snapshot')
    def test_stale_replace_during_close_keeps_the_next_connection(
        self,
        mock_load,
        mock_save,
    ) -> None:
        mock_load.return_value = {'connected': False, 'message': None, 'quotes': []}
        runner = self._runner()
        runner._wakeup.wait = lambda timeout=None: False
        built = {'n': 0}

        def _wait(timeout=None) -> bool:
            if built['n'] > 3:
                runner._stop_event.set()
            return runner._stop_event.is_set()

        runner._stop_event.wait = _wait

        def _send(method, args, on_invocation=None, **kwargs) -> None:
            if method == 'UnsubscribeContractQuotes':
                completion = MagicMock()
                completion.result = 4
                completion.error = None
                runner._on_subscribe_completion(completion, contract_id=args[0])

        def _build() -> MagicMock:
            built['n'] += 1
            if built['n'] > 3:
                runner._stop_event.set()
            hub = MagicMock()
            hub.send.side_effect = _send
            hub.start.side_effect = lambda: True
            return hub

        polls = {'n': 0}

        def _connected() -> bool:
            polls['n'] += 1
            if polls['n'] == 1:
                runner._on_market_data_replaced()
                return True
            if built['n'] >= 2 and polls['n'] == 2:
                return True
            runner._stop_event.set()
            return False

        with patch.object(runner, '_build_hub', side_effect=_build):
            with patch.object(runner, '_wait_for_hub_connection', return_value=True):
                with patch.object(runner, '_hub_is_connected', side_effect=_connected):
                    runner.start()
        self.assertEqual(built['n'], 2)
        self.assertFalse(runner._session_revoked)

    @override_settings(MARKET_QUOTES_HUB_RECONNECT_INTERVALS=[30, 60, 120, 300, 600])
    @patch('integrations.topstepx_market_hub.save_snapshot')
    @patch('integrations.topstepx_market_hub.load_snapshot')
    def test_plain_disconnect_reconnects_with_same_token(
        self,
        mock_load,
        mock_save,
    ) -> None:
        mock_load.return_value = {'connected': False, 'message': None, 'quotes': []}
        factory = MagicMock(return_value='other-session')
        runner = TopStepXMarketHubRunner(
            user_id=42,
            auth_token='same-session',
            contracts=self._runner().contracts,
            token_factory=factory,
        )
        runner._wakeup.wait = lambda timeout=None: False
        delays: list[float | None] = []

        def _wait(timeout=None) -> bool:
            delays.append(timeout)
            return len(delays) >= 2

        runner._stop_event.wait = _wait
        polls = {'n': 0}

        def _connected() -> bool:
            polls['n'] += 1
            if polls['n'] in (1, 3):
                return True
            if polls['n'] >= 4:
                runner._stop_event.set()
            return False

        with patch.object(runner, '_build_hub', return_value=MagicMock()) as mock_build:
            mock_build.return_value.start.return_value = True
            with patch.object(runner, '_wait_for_hub_connection', return_value=True):
                with patch.object(runner, '_hub_is_connected', side_effect=_connected):
                    runner.start()
        self.assertGreaterEqual(mock_build.call_count, 2)
        self.assertEqual(runner.auth_token, 'same-session')
        factory.assert_not_called()
        self.assertGreaterEqual(delays[0], 30)

    @patch('integrations.topstepx_market_hub.save_snapshot')
    @patch('integrations.topstepx_market_hub.load_snapshot')
    def test_http_500_is_not_retried_as_connection_limit(self, mock_load, mock_save) -> None:
        mock_load.return_value = {'connected': False, 'message': None, 'quotes': []}
        runner = self._runner()
        hub = MagicMock()
        hub.start.side_effect = HTTPError(
            'https://rtc.example/hub',
            500,
            'Server Error',
            {},
            None,
        )
        with patch.object(runner, '_build_hub', return_value=hub):
            with self.assertRaises(TopStepXApiError) as ctx:
                runner.start()
        self.assertEqual(ctx.exception.error_code, 'market_hub_start_failed')
        self.assertEqual(runner._rate_limit_count, 0)
        hub.stop.assert_called()

    def test_on_open_drops_stale_replace_then_accepts_a_new_one(self) -> None:
        runner = self._runner()
        runner._market_data_replaced = True
        runner._accept_market_replace = False
        with patch.object(runner, '_mark_integration_connected'):
            with patch.object(runner, '_schedule_subscribe_after_open'):
                runner._on_open()
        self.assertFalse(runner._market_data_replaced)
        runner._on_market_data_replaced()
        self.assertTrue(runner._market_data_replaced)

    def test_connection_limit_and_session_signals(self) -> None:
        limit_error = HTTPError(
            'https://rtc.example/hub',
            429,
            'Too Many Requests',
            {},
            None,
        )
        self.assertTrue(is_connection_limit_error(limit_error))
        self.assertTrue(is_connection_limit_error(Exception('Handshake failed: HTTP/1.1 429 Too Many Requests')))
        self.assertFalse(is_connection_limit_error(Exception('HTTP 401')))
        self.assertFalse(is_connection_limit_error(Exception('read 429 bytes')))
        self.assertTrue(is_market_data_replaced_signal(4))
        self.assertTrue(is_market_data_replaced_signal('GatewayMarketDataReplaced'))
        self.assertTrue(is_market_data_replaced_signal({'errorCode': 4}))
        self.assertFalse(is_market_data_replaced_signal('HTTP 429'))
        self.assertTrue(is_gateway_logout_signal('GatewayLogout'))
        self.assertFalse(is_gateway_logout_signal('GatewayMarketDataReplaced'))

    def test_hub_url_with_access_token(self) -> None:
        runner = self._runner()
        url = runner._hub_url_with_access_token('abc123')
        self.assertEqual(url, 'https://rtc.topstepx.com/hubs/market?access_token=abc123')

    @patch('integrations.topstepx_market_hub.update_quote_in_snapshot')
    def test_on_gateway_quote_resolves_contract_from_list_hint(self, mock_update) -> None:
        """Quote partiel sans champ contract : résolution via contract_id en tête de liste."""
        runner = self._runner()
        runner._on_gateway_quote(
            [
                'CON.F.US.ENQ.M26',
                {
                    'symbol': 'F.US.ENQ',
                    'bestBid': 29977.25,
                    'bestAsk': 29978.25,
                    'lastUpdated': '2026-05-25T05:52:45.5242382+00:00',
                },
            ],
        )
        mock_update.assert_called_once()
        quote = mock_update.call_args[0][0]
        self.assertEqual(quote['key'], 'nasdaq')
        self.assertNotIn('last_price', quote)
