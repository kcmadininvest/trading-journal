from datetime import date, datetime, timedelta
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase

from trades.models import DayStrategyCompliance, ImportedTrade, TradeStrategy, TradingAccount
from trades.models_rollup import STRATEGY_ROOT_UNASSIGNED, TradeDailyRollup
from trades.services.rollup_service import (
    get_daily_aggregates_from_rollups,
    handle_trade_rollup_update,
    rebuild_rollups_for_user,
    resolve_strategy_root_id,
)
from trades.stats_response_cache import (
    build_stats_cache_key,
    get_cached_stats_response,
    invalidate_user_stats_cache,
    set_cached_stats_response,
)

User = get_user_model()


class StatsResponseCacheTests(TestCase):
    def test_cache_roundtrip(self):
        params = {'start_date': '2026-01-01', 'end_date': '2026-01-31'}
        key = build_stats_cache_key(42, 'dashboard_summary', params)
        self.assertIn('stats:v3:dashboard_summary:42:', key)
        self.assertIsNone(get_cached_stats_response(42, 'dashboard_summary', params))
        payload = {'count': 1, 'daily_aggregates': []}
        set_cached_stats_response(42, 'dashboard_summary', params, payload)
        self.assertEqual(get_cached_stats_response(42, 'dashboard_summary', params), payload)
        from django.core.cache import cache
        cache.clear()
        self.assertIsNone(get_cached_stats_response(42, 'dashboard_summary', params))


class RollupServiceTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='rollup_user', password='testpass123')
        self.account = TradingAccount.objects.create(
            user=self.user,
            name='Test',
            initial_capital=Decimal('10000'),
        )

    def test_resolve_strategy_root_unassigned(self):
        self.assertEqual(resolve_strategy_root_id(self.user, None), STRATEGY_ROOT_UNASSIGNED)

    def _create_trade(self, external_trade_id, trade_day, net_pnl, pnl=None):
        entered = datetime.combine(trade_day, datetime.min.time().replace(hour=10))
        return ImportedTrade.objects.create(
            user=self.user,
            trading_account=self.account,
            external_trade_id=external_trade_id,
            contract_name='ES',
            trade_type='Long',
            entered_at=entered,
            exited_at=entered + timedelta(hours=1),
            entry_price=Decimal('100.000000000'),
            exit_price=Decimal('101.000000000'),
            size=Decimal('1.0000'),
            trade_day=trade_day,
            net_pnl=Decimal(net_pnl),
            pnl=Decimal(pnl if pnl is not None else net_pnl),
        )

    def test_rollup_incremental_on_trade(self):
        trade = self._create_trade('T1', date(2026, 6, 1), '100')
        handle_trade_rollup_update(trade)
        rollup = TradeDailyRollup.objects.get(
            user=self.user,
            trading_account=self.account,
            trade_day=date(2026, 6, 1),
            strategy_root_id=STRATEGY_ROOT_UNASSIGNED,
        )
        self.assertEqual(rollup.trade_count, 1)
        self.assertEqual(rollup.pnl_net, Decimal('100.00'))

    def test_daily_aggregates_from_rollups(self):
        TradeDailyRollup.objects.create(
            user=self.user,
            trading_account=self.account,
            trade_day=date(2026, 6, 1),
            strategy_root_id=STRATEGY_ROOT_UNASSIGNED,
            pnl_net=Decimal('50'),
            trade_count=2,
            win_count=1,
            loss_count=1,
        )
        rows = get_daily_aggregates_from_rollups(
            self.user,
            [self.account.id],
            date(2026, 6, 1),
            date(2026, 6, 1),
            None,
        )
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['pnl'], 50.0)
        self.assertEqual(rows[0]['trade_count'], 2)

    def test_rebuild_rollups_for_user(self):
        self._create_trade('T2', date(2026, 6, 2), '-20', '-18')
        count = rebuild_rollups_for_user(self.user.id)
        self.assertEqual(count, 1)

    def test_distinct_user_ids_for_rebuild_command_ignores_model_ordering(self):
        """Meta.ordering sur ImportedTrade ne doit pas dupliquer user_id dans --all."""
        self._create_trade('T4a', date(2026, 6, 4), '5', '5')
        self._create_trade('T4b', date(2026, 6, 5), '7', '7')
        raw = list(ImportedTrade.objects.values_list('user_id', flat=True).distinct())
        fixed = list(
            ImportedTrade.objects.order_by().values_list('user_id', flat=True).distinct()
        )
        self.assertGreater(len(raw), len(fixed))
        self.assertEqual(fixed.count(self.user.id), 1)

    @patch('trades.tasks.schedule_debounced_stats_invalidation')
    def test_trade_signal_invalidates_cache(self, mock_schedule):
        from trades.stats_response_cache import set_cached_stats_response

        params = {'start_date': '', 'end_date': ''}
        set_cached_stats_response(self.user.id, 'dashboard_summary', params, {'count': 0})
        self._create_trade('T3', date(2026, 6, 3), '10', '12')
        mock_schedule.assert_called_with(self.user.id)

    @patch('trades.stats_response_cache.invalidate_user_stats_cache')
    def test_trade_strategy_save_invalidates_cache(self, mock_invalidate):
        trade = self._create_trade('T5', date(2026, 6, 5), '15', '15')
        TradeStrategy.objects.create(
            user=self.user,
            trade=trade,
            strategy_respected=True,
            tp1_reached=False,
            tp2_plus_reached=False,
        )
        mock_invalidate.assert_called_with(self.user.id)

    @patch('trades.stats_response_cache.invalidate_user_stats_cache')
    def test_day_compliance_save_invalidates_cache(self, mock_invalidate):
        DayStrategyCompliance.objects.create(
            user=self.user,
            trading_account=self.account,
            date=date(2026, 6, 6),
            strategy_respected=True,
        )
        mock_invalidate.assert_called_with(self.user.id)


class RollupPendingBypassTests(TestCase):
    def setUp(self):
        from rest_framework.test import APIClient

        from accounts.models import UserPreferences

        self.user = User.objects.create_user(
            email='rollup-pending@example.com',
            username='rollup_pending',
            password='testpass123',
        )
        UserPreferences.objects.get_or_create(user=self.user)
        self.account = TradingAccount.objects.create(
            user=self.user,
            name='Pending',
            initial_capital=Decimal('10000'),
            status='active',
            is_default=True,
        )
        entered = datetime(2026, 6, 15, 10, 0)
        ImportedTrade.objects.create(
            user=self.user,
            trading_account=self.account,
            external_trade_id='pending-1',
            contract_name='ES',
            trade_type='Long',
            entered_at=entered,
            exited_at=entered,
            entry_price=Decimal('100'),
            exit_price=Decimal('101'),
            size=Decimal('1'),
            trade_day=entered.date(),
            pnl=Decimal('100'),
            net_pnl=Decimal('100'),
        )
        TradeDailyRollup.objects.update_or_create(
            user=self.user,
            trading_account=self.account,
            trade_day=entered.date(),
            strategy_root_id=STRATEGY_ROOT_UNASSIGNED,
            defaults={
                'pnl_net': Decimal('1'),
                'pnl_gross': Decimal('1'),
                'trade_count': 1,
            },
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        self.cache_params = {
            'trading_account': str(self.account.pk),
            'start_date': '',
            'end_date': '',
            'position_strategy': '',
            'pnl_display': 'net',
            'include_trade_metrics': '',
        }

    def test_pending_key_bypasses_stale_rollup_and_skips_cache(self):
        from django.core.cache import cache

        from trades.services.rollup_service import rollup_pending_cache_key

        pending_key = rollup_pending_cache_key(self.user.id)
        cache.set(
            pending_key,
            [[self.account.id, '2026-06-15', STRATEGY_ROOT_UNASSIGNED]],
            timeout=120,
        )

        live = self.client.get(
            '/api/trades/dashboard-summary/',
            {'trading_account': self.account.pk},
        )
        self.assertEqual(live.status_code, 200)
        self.assertEqual(live.json()['daily_aggregates'][0]['pnl'], 100.0)
        self.assertIsNone(
            get_cached_stats_response(self.user.id, 'dashboard_summary', self.cache_params)
        )

        cache.delete(pending_key)
        rolled = self.client.get(
            '/api/trades/dashboard-summary/',
            {'trading_account': self.account.pk},
        )
        self.assertEqual(rolled.status_code, 200)
        self.assertEqual(rolled.json()['daily_aggregates'][0]['pnl'], 1.0)
        cached = get_cached_stats_response(self.user.id, 'dashboard_summary', self.cache_params)
        self.assertIsNotNone(cached)
        self.assertEqual(cached['daily_aggregates'][0]['pnl'], 1.0)

    def test_rebuild_removes_pending_key_only_after_recalculate(self):
        from django.core.cache import cache

        from trades.services.rollup_service import rollup_pending_cache_key
        from trades.tasks import rebuild_pending_rollups

        pending_key = rollup_pending_cache_key(self.user.id)
        cache.set(
            pending_key,
            [[self.account.id, date(2026, 6, 15), STRATEGY_ROOT_UNASSIGNED]],
            timeout=120,
        )
        seen = {}

        def spy(*_args, **_kwargs):
            seen['during'] = cache.get(pending_key)

        with patch('trades.services.rollup_service.recalculate_rollup_bucket', side_effect=spy), patch(
            'trades.tasks.schedule_debounced_stats_invalidation'
        ):
            rebuild_pending_rollups.run(self.user.id)

        self.assertTrue(seen['during'])
        self.assertIsNone(cache.get(pending_key))
