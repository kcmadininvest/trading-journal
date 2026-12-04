"""Non-régression dashboard-summary : structure et champs stables sur fixtures."""
from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone
from rest_framework.request import Request
from rest_framework.test import APIClient, APIRequestFactory

from accounts.models import User, UserPreferences
from trades.models import ImportedTrade, TradingAccount
from trades.services.dashboard_summary_service import compute_dashboard_summary_payload
from trades.services.stats_bundle_service import compute_dashboard_slice


class DashboardSummarySnapshotTests(TestCase):
    EXPECTED_TOP_KEYS = {
        'daily_aggregates',
        'trades',
        'strategies',
        'compliance_stats',
        'active_days',
        'count',
        'period_performance',
        'recent_trades',
        'balance_context',
    }

    COMPLIANCE_KEYS = {
        'current_streak',
        'current_streak_start',
        'current_streak_trades',
        'current_not_respect_streak',
        'best_streak',
        'next_badge',
        'next_record_milestone',
    }

    def setUp(self) -> None:
        self.user = User.objects.create_user(
            email='dash-snap@example.com',
            username='dash_snap',
            password='testpass123',
        )
        UserPreferences.objects.get_or_create(user=self.user)
        self.account = TradingAccount.objects.create(
            user=self.user,
            name='Snap',
            initial_capital=Decimal('10000'),
            status='active',
            is_default=True,
        )
        entered = datetime(2026, 6, 15, 10, 0)
        ImportedTrade.objects.create(
            user=self.user,
            trading_account=self.account,
            external_trade_id='snap-1',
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
        self.factory = APIRequestFactory()
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def _payload_via_service(self) -> dict:
        wsgi = self.factory.get(
            '/api/trades/dashboard-summary/',
            {'trading_account': str(self.account.pk)},
        )
        request = Request(wsgi)
        request.user = self.user
        return compute_dashboard_summary_payload(request)

    def test_service_and_api_payload_match(self) -> None:
        service_payload = self._payload_via_service()
        api_payload = self.client.get(
            '/api/trades/dashboard-summary/',
            {'trading_account': self.account.pk},
        ).json()

        for key in self.EXPECTED_TOP_KEYS - {'balance_context'}:
            self.assertIn(key, service_payload)
            self.assertIn(key, api_payload)

        self.assertEqual(service_payload['count'], api_payload['count'])
        self.assertEqual(
            service_payload['period_performance']['day']['pnl'],
            api_payload['period_performance']['day']['pnl'],
        )

    def test_compliance_stats_structure_unchanged(self) -> None:
        payload = self._payload_via_service()
        compliance = payload['compliance_stats']
        for key in self.COMPLIANCE_KEYS:
            self.assertIn(key, compliance)

    def test_balance_context_present_for_account(self) -> None:
        payload = self._payload_via_service()
        self.assertIn('balance_context', payload)
        self.assertIn('current_balance', payload['balance_context'])


class DashboardTradeMetricsBeyondSliceTests(TestCase):
    def setUp(self) -> None:
        self.user = User.objects.create_user(
            email='dash-cap@example.com',
            username='dash_cap',
            password='testpass123',
        )
        UserPreferences.objects.get_or_create(user=self.user)
        self.account = TradingAccount.objects.create(
            user=self.user,
            name='Cap',
            initial_capital=Decimal('10000'),
            status='active',
            is_default=True,
        )
        start = timezone.make_aware(datetime(2024, 1, 1, 10, 0))
        trades = []
        for index in range(501):
            entered = start + timedelta(days=index)
            is_oldest = index == 0
            trades.append(ImportedTrade(
                user=self.user,
                trading_account=self.account,
                external_trade_id=f'cap-{index}',
                contract_name='ES',
                trade_type='Long',
                entered_at=entered,
                exited_at=entered + timedelta(minutes=3 if is_oldest else 8),
                entry_price=Decimal('100'),
                exit_price=Decimal('101'),
                size=Decimal('1'),
                trade_day=entered.date(),
                pnl=Decimal('999') if is_oldest else Decimal('1'),
                net_pnl=Decimal('999') if is_oldest else Decimal('1'),
                trade_duration=timedelta(minutes=3 if is_oldest else 8),
            ))
        ImportedTrade.objects.bulk_create(trades)
        self.factory = APIRequestFactory()

    def _request(self, **params) -> Request:
        query = {'trading_account': str(self.account.pk), **params}
        wsgi = self.factory.get('/api/trades/dashboard-summary/', query)
        request = Request(wsgi)
        request.user = self.user
        return request

    def test_metrics_include_trade_outside_the_500_list(self) -> None:
        payload = compute_dashboard_summary_payload(self._request())
        listed_ids = [trade['external_trade_id'] for trade in payload['trades']]

        self.assertEqual(len(listed_ids), 500)
        self.assertEqual(listed_ids[0], 'cap-500')
        self.assertNotIn('cap-0', listed_ids)
        self.assertEqual(len(payload['daily_aggregates']), 501)
        self.assertAlmostEqual(payload['trade_metrics']['total_pnl'], 1499.0)
        self.assertEqual(payload['trade_metrics']['decided_count'], 501)
        short_bucket = next(
            row for row in payload['trade_metrics']['duration_distribution']
            if row['label'] == '< 5m'
        )
        self.assertEqual(short_bucket['winning'], 1)
        self.assertEqual(short_bucket['total'], 1)

    def test_lists_disabled_keeps_full_metrics(self) -> None:
        payload = compute_dashboard_summary_payload(
            self._request(),
            include_lists=False,
        )
        self.assertEqual(payload['trades'], [])
        self.assertEqual(len(payload['daily_aggregates']), 501)
        self.assertAlmostEqual(payload['trade_metrics']['total_pnl'], 1499.0)

    def test_slice_and_opt_out_omit_trade_metrics(self) -> None:
        request = self._request()
        sliced = compute_dashboard_slice(request)
        self.assertNotIn('trade_metrics', sliced)
        self.assertEqual(len(sliced['daily_aggregates']), 501)

        opted_out = compute_dashboard_summary_payload(
            self._request(include_trade_metrics='0'),
        )
        self.assertNotIn('trade_metrics', opted_out)
