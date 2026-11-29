import threading
import time
import types
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import AppSettings
from billing.models import BillingPlatformSettings, CustomerSubscription, StripeWebhookEvent
from billing.permissions import user_has_premium_access
from billing.services import process_stripe_event

User = get_user_model()


class BillingPermissionTests(TestCase):
    def test_admin_has_access_without_subscription(self):
        admin = User.objects.create_user(
            email='admin@example.com',
            username='admin',
            password='test1234',
            role='admin',
        )
        self.assertTrue(user_has_premium_access(admin))

    def test_trialing_subscription_grants_access(self):
        user = User.objects.create_user(
            email='user@example.com',
            username='user',
            password='test1234',
            role='user',
        )
        CustomerSubscription.objects.create(
            user=user,
            stripe_customer_id='cus_123',
            stripe_subscription_id='sub_123',
            stripe_price_id='price_123',
            status=CustomerSubscription.STATUS_TRIALING,
            current_period_end=timezone.now() + timedelta(days=10),
        )
        self.assertTrue(user_has_premium_access(user))

    def test_user_without_subscription_has_no_access_when_restrictions_enabled(self):
        user = User.objects.create_user(
            email='free@example.com',
            username='free',
            password='test1234',
            role='user',
        )
        AppSettings.get_solo().premium_restrictions_enabled = True
        AppSettings.get_solo().save()
        self.assertFalse(user_has_premium_access(user))

    def test_user_without_subscription_has_access_when_restrictions_disabled(self):
        user = User.objects.create_user(
            email='free2@example.com',
            username='free2',
            password='test1234',
            role='user',
        )
        settings_obj = AppSettings.get_solo()
        settings_obj.premium_restrictions_enabled = False
        settings_obj.save()
        self.assertTrue(user_has_premium_access(user))


class BillingApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            email='regular@example.com',
            username='regular',
            password='test1234',
            role='user',
        )
        self.admin = User.objects.create_user(
            email='admin2@example.com',
            username='admin2',
            password='test1234',
            role='admin',
        )

    def test_subscription_status_inactive_for_regular_user_without_subscription(self):
        self.client.force_authenticate(self.user)
        response = self.client.get('/api/billing/subscription/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['access_state'], 'inactive')

    @override_settings(STRIPE_SECRET_KEY='sk_test_x', STRIPE_PRICE_PREMIUM_ID='price_x')
    def test_checkout_rejected_for_admin(self):
        self.client.force_authenticate(self.admin)
        response = self.client.post('/api/billing/checkout-session/', {}, format='json')
        self.assertEqual(response.status_code, 400)

    @override_settings(STRIPE_SECRET_KEY='sk_test_x', STRIPE_PRICE_PREMIUM_ID='price_x')
    def test_checkout_uses_trial_period_from_settings(self):
        BillingPlatformSettings.get_solo()
        settings_obj = BillingPlatformSettings.get_solo()
        settings_obj.trial_period_days = 21
        settings_obj.save()

        stripe_stub = types.SimpleNamespace()
        stripe_stub.api_key = ''
        stripe_stub.Customer = types.SimpleNamespace(
            create=lambda **kwargs: type('Customer', (), {'id': 'cus_123'})
        )
        call_kwargs = {}

        def checkout_create(**kwargs):
            call_kwargs.update(kwargs)
            return type(
                'Session',
                (),
                {'id': 'cs_123', 'url': 'https://checkout.stripe.test'},
            )
        stripe_stub.checkout = types.SimpleNamespace(
            Session=types.SimpleNamespace(create=checkout_create)
        )

        with patch.dict('sys.modules', {'stripe': stripe_stub}):
            self.client.force_authenticate(self.user)
            response = self.client.post('/api/billing/checkout-session/', {}, format='json')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['session_id'], 'cs_123')
        self.assertEqual(call_kwargs['subscription_data']['trial_period_days'], 21)


def _subscription_event(event_id, user, *, created, status, event_type='customer.subscription.updated'):
    return {
        'id': event_id,
        'type': event_type,
        'created': created,
        'data': {
            'object': {
                'id': 'sub_order',
                'customer': 'cus_order',
                'status': status,
                'metadata': {'user_id': str(user.id)},
                'items': {'data': []},
            }
        },
    }


@patch('billing.services.process_stripe_event_async.delay')
class StripeWebhookProcessingTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email='stripe@example.com',
            username='stripe_user',
            password='test1234',
            role='user',
        )

    def _status(self):
        return CustomerSubscription.objects.get(stripe_subscription_id='sub_order').status

    def test_same_event_is_applied_once(self, _delay):
        event = _subscription_event('evt_dup', self.user, created=100, status='active')
        with patch('billing.services.upsert_subscription_from_payload') as upsert:
            self.assertTrue(process_stripe_event(event))
            self.assertFalse(process_stripe_event(event))
        self.assertEqual(upsert.call_count, 1)

    def test_older_event_does_not_override_newer_state(self, _delay):
        newer = _subscription_event('evt_new', self.user, created=200, status='active')
        older = _subscription_event('evt_old', self.user, created=100, status='canceled')

        process_stripe_event(newer)
        self.assertTrue(process_stripe_event(older))

        self.assertEqual(self._status(), 'active')
        self.assertTrue(StripeWebhookEvent.objects.get(event_id='evt_old').processed)

    def test_events_in_order_are_all_applied(self, _delay):
        process_stripe_event(_subscription_event('evt_1', self.user, created=100, status='trialing'))
        process_stripe_event(_subscription_event('evt_2', self.user, created=200, status='canceled'))
        self.assertEqual(self._status(), 'canceled')

    def test_async_post_processing_enqueued_after_commit(self, delay):
        event = _subscription_event('evt_commit', self.user, created=100, status='active')
        with self.captureOnCommitCallbacks(execute=False) as callbacks:
            process_stripe_event(event)
            delay.assert_not_called()
        self.assertEqual(len(callbacks), 1)
        callbacks[0]()
        delay.assert_called_once_with(event_id='evt_commit', event_type='customer.subscription.updated')


@patch('billing.services.process_stripe_event_async.delay')
class StripeWebhookConcurrencyTests(TransactionTestCase):
    def test_concurrent_deliveries_of_same_event_apply_once(self, _delay):
        user = User.objects.create_user(
            email='stripe-concurrent@example.com',
            username='stripe_concurrent',
            password='test1234',
            role='user',
        )
        event = _subscription_event('evt_race', user, created=100, status='active')
        barrier = threading.Barrier(2)
        calls = []
        results = []
        errors = []

        def slow_upsert(payload):
            calls.append(payload['id'])
            time.sleep(0.3)

        def deliver():
            try:
                barrier.wait(timeout=5)
                results.append(process_stripe_event(event))
            except Exception as exc:  # pragma: no cover - remonté par l'assertion ci-dessous
                errors.append(exc)
            finally:
                connection.close()

        with patch('billing.services.upsert_subscription_from_payload', side_effect=slow_upsert):
            threads = [threading.Thread(target=deliver) for _ in range(2)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=10)

        self.assertEqual(errors, [])
        self.assertEqual(len(calls), 1)
        self.assertEqual(sorted(results), [False, True])

