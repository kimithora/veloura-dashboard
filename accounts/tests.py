"""Test otomatis fondasi sistem (Fase 1): autentikasi, role, dan routing dashboard."""
from django.test import TestCase
from django.urls import reverse

from accounts.models import Role, User


def _make_user(username, role_code=None, password='pass1234'):
    role = None
    if role_code:
        role, _ = Role.objects.get_or_create(
            code=role_code, defaults={'name': role_code.title()}
        )
    return User.objects.create_user(
        username=username, password=password, role=role,
    )


class AuthTests(TestCase):
    def test_login_page_renders(self):
        resp = self.client.get(reverse('accounts:login'))
        self.assertEqual(resp.status_code, 200)

    def test_login_success_redirects_to_dashboard(self):
        _make_user('adm_auth', 'ADMIN')
        resp = self.client.post(
            reverse('accounts:login'),
            {'username': 'adm_auth', 'password': 'pass1234'},
        )
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp.url, reverse('core:dashboard'))

    def test_login_with_wrong_password_stays_on_login(self):
        _make_user('adm_auth2', 'ADMIN')
        resp = self.client.post(
            reverse('accounts:login'),
            {'username': 'adm_auth2', 'password': 'salah'},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(resp.context['user'].is_authenticated)

    def test_register_is_disabled(self):
        resp = self.client.get(reverse('accounts:register'))
        self.assertRedirects(resp, reverse('accounts:login'))

    def test_logout_requires_login(self):
        resp = self.client.get(reverse('accounts:logout'))
        self.assertEqual(resp.status_code, 302)
        self.assertIn(reverse('accounts:login'), resp.url)

    def test_logout_ends_session(self):
        user = _make_user('csh_auth', 'CASHIER')
        self.client.force_login(user)
        resp = self.client.get(reverse('accounts:logout'), follow=True)
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(resp.context['user'].is_authenticated)


class RoleRoutingTests(TestCase):
    def setUp(self):
        self.admin = _make_user('adm_route', 'ADMIN')
        self.cashier = _make_user('csh_route', 'CASHIER')
        self.designer = _make_user('dsn_route', 'DESIGNER')

    def test_anonymous_root_redirects_to_login(self):
        resp = self.client.get(reverse('core:dashboard'))
        self.assertEqual(resp.status_code, 302)
        self.assertIn(reverse('accounts:login'), resp.url)

    def test_root_redirects_by_role(self):
        cases = [
            (self.admin, reverse('core:admin_dashboard')),
            (self.cashier, reverse('core:cashier_dashboard')),
            (self.designer, reverse('core:designer_dashboard')),
        ]
        for user, expected in cases:
            self.client.force_login(user)
            resp = self.client.get(reverse('core:dashboard'))
            self.assertEqual(resp.status_code, 302, user.username)
            self.assertEqual(resp.url, expected, user.username)
            self.client.logout()

    def test_each_role_can_open_own_dashboard(self):
        cases = [
            (self.admin, reverse('core:admin_dashboard')),
            (self.cashier, reverse('core:cashier_dashboard')),
            (self.designer, reverse('core:designer_dashboard')),
        ]
        for user, url in cases:
            self.client.force_login(user)
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200, user.username)
            self.client.logout()

    def test_dashboards_forbidden_for_other_roles(self):
        forbidden = [
            (self.admin, [reverse('core:cashier_dashboard'),
                          reverse('core:designer_dashboard')]),
            (self.cashier, [reverse('core:admin_dashboard'),
                            reverse('core:designer_dashboard')]),
            (self.designer, [reverse('core:admin_dashboard'),
                             reverse('core:cashier_dashboard')]),
        ]
        for user, urls in forbidden:
            self.client.force_login(user)
            for url in urls:
                resp = self.client.get(url)
                self.assertEqual(resp.status_code, 403, '{} -> {}'.format(user.username, url))
            self.client.logout()

    def test_user_without_role_gets_403(self):
        orphan = _make_user('tanpa_role', None)
        self.client.force_login(orphan)
        resp = self.client.get(reverse('core:dashboard'))
        self.assertEqual(resp.status_code, 403)

    def test_health_check_is_public(self):
        resp = self.client.get(reverse('core:health_check'))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()['status'], 'ok')

    def test_role_model_codes(self):
        self.assertEqual(
            sorted(Role.objects.values_list('code', flat=True)),
            ['ADMIN', 'CASHIER', 'DESIGNER'],
        )
        self.assertTrue(self.admin.has_role('ADMIN'))
        self.assertFalse(self.admin.has_role('DESIGNER'))
        self.assertTrue(self.designer.can_access('ADMIN', 'DESIGNER'))
