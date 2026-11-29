"""Un changement de rôle doit retirer les groupes/permissions de l'ancien rôle (anti-persistance admin)."""
from django.contrib.admin.sites import AdminSite
from rest_framework.test import APITestCase
from rolepermissions.checkers import has_permission, has_role

from accounts.admin import UserAdmin
from accounts.models import User
from accounts.roles import Admin, User as UserRole, sync_user_role

ADMIN_USERS_URL = '/api/accounts/admin/users/'


def _make_user(suffix: str, role: str) -> User:
    user = User.objects.create_user(
        email=f'role-sync-{suffix}@example.com',
        username=f'role_sync_{suffix}',
        password='testpass123',
        role=role,
    )
    sync_user_role(user)
    return user


class AdminDemotionApiTests(APITestCase):
    def setUp(self) -> None:
        self.admin = _make_user('admin', 'admin')
        self.other_admin = _make_user('other-admin', 'admin')

    def test_demoted_admin_loses_admin_role_and_permissions(self) -> None:
        self.client.force_authenticate(user=self.admin)
        response = self.client.patch(
            f'{ADMIN_USERS_URL}{self.other_admin.id}/', {'role': 'user'}, format='json'
        )
        self.assertEqual(response.status_code, 200, response.data)

        demoted = User.objects.get(pk=self.other_admin.pk)
        self.assertEqual(demoted.role, 'user')
        self.assertFalse(has_role(demoted, Admin))
        self.assertTrue(has_role(demoted, UserRole))
        for perm in ('view_all_users', 'change_users', 'delete_users', 'view_system_statistics'):
            self.assertFalse(has_permission(demoted, perm), perm)
        self.assertTrue(has_permission(demoted, 'view_own_trades'))

    def test_demoted_admin_is_refused_on_admin_endpoints(self) -> None:
        self.client.force_authenticate(user=self.admin)
        self.client.patch(f'{ADMIN_USERS_URL}{self.other_admin.id}/', {'role': 'user'}, format='json')

        demoted = User.objects.get(pk=self.other_admin.pk)
        self.client.force_authenticate(user=demoted)

        self.assertEqual(self.client.get(ADMIN_USERS_URL).status_code, 403)
        self.assertEqual(self.client.get('/api/accounts/admin/stats/').status_code, 403)
        self.assertEqual(self.client.delete(f'{ADMIN_USERS_URL}{self.admin.id}/').status_code, 403)
        self.assertTrue(User.objects.filter(pk=self.admin.pk).exists())

    def test_demoted_admin_cannot_promote_itself_back(self) -> None:
        self.client.force_authenticate(user=self.admin)
        self.client.patch(f'{ADMIN_USERS_URL}{self.other_admin.id}/', {'role': 'user'}, format='json')

        demoted = User.objects.get(pk=self.other_admin.pk)
        self.client.force_authenticate(user=demoted)
        response = self.client.patch(f'{ADMIN_USERS_URL}{demoted.id}/', {'role': 'admin'}, format='json')

        self.assertEqual(response.status_code, 403)
        demoted.refresh_from_db()
        self.assertEqual(demoted.role, 'user')
        self.assertFalse(has_role(demoted, Admin))

    def test_promotion_grants_admin_access(self) -> None:
        regular = _make_user('regular', 'user')
        self.client.force_authenticate(user=self.admin)
        response = self.client.patch(f'{ADMIN_USERS_URL}{regular.id}/', {'role': 'admin'}, format='json')
        self.assertEqual(response.status_code, 200, response.data)

        promoted = User.objects.get(pk=regular.pk)
        self.assertTrue(has_permission(promoted, 'view_all_users'))
        self.client.force_authenticate(user=promoted)
        self.assertEqual(self.client.get(ADMIN_USERS_URL).status_code, 200)

    def test_unchanged_role_still_repairs_inconsistent_legacy_state(self) -> None:
        # État hérité de l'ancien code : role='user' mais toujours dans le groupe admin.
        legacy = _make_user('legacy', 'user')
        Admin.assign_role_to_user(legacy)
        self.assertTrue(has_permission(legacy, 'view_all_users'))

        self.client.force_authenticate(user=self.admin)
        response = self.client.patch(f'{ADMIN_USERS_URL}{legacy.id}/', {'role': 'user'}, format='json')
        self.assertEqual(response.status_code, 200, response.data)

        repaired = User.objects.get(pk=legacy.pk)
        self.assertFalse(has_role(repaired, Admin))
        self.assertFalse(has_permission(repaired, 'view_all_users'))


class _StubAdminForm:
    def __init__(self, instance: User) -> None:
        self.instance = instance

    def save_m2m(self) -> None:
        # Le formulaire admin réenregistre les groupes : on simule un groupe admin resté coché.
        Admin.assign_role_to_user(self.instance)


class DjangoAdminRoleSyncTests(APITestCase):
    def test_django_admin_save_syncs_groups_with_role(self) -> None:
        user = _make_user('django-admin', 'user')
        model_admin = UserAdmin(User, AdminSite())

        model_admin.save_related(request=None, form=_StubAdminForm(user), formsets=[], change=True)

        refreshed = User.objects.get(pk=user.pk)
        self.assertFalse(has_role(refreshed, Admin))
        self.assertFalse(has_permission(refreshed, 'view_all_users'))
        self.assertTrue(has_role(refreshed, UserRole))
