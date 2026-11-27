"""Smoke tests untuk modul analytics (Phase 6)."""
from django.test import TestCase
from django.urls import reverse

from accounts.models import User, Role
from sales.models import Transaction


def _make_user(username, role_code):
    role, _ = Role.objects.get_or_create(
        code=role_code, defaults={'name': role_code.title()}
    )
    return User.objects.create_user(
        username=username, password='pass1234', role=role,
    )


class AnalyticsViewTests(TestCase):
    def setUp(self):
        self.admin = _make_user('adm', 'ADMIN')
        self.cashier = _make_user('csh', 'CASHIER')
        self.designer = _make_user('dsn', 'DESIGNER')

    def test_analytics_requires_admin(self):
        self.client.force_login(self.cashier)
        resp = self.client.get(reverse('analytics:index'))
        self.assertEqual(resp.status_code, 403)

    def test_analytics_renders_for_admin(self):
        self.client.force_login(self.admin)
        resp = self.client.get(reverse('analytics:index'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Tren Penjualan')

    def test_analytics_empty_db_no_error(self):
        # DB tanpa data bisnis tidak boleh error.
        self.client.force_login(self.admin)
        resp = self.client.get(reverse('analytics:index'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'No sales yet')

    def test_report_renders_and_csv(self):
        self.client.force_login(self.admin)
        resp = self.client.get(reverse('analytics:report'))
        self.assertEqual(resp.status_code, 200)
        resp_csv = self.client.get(reverse('analytics:report') + '?format=csv')
        self.assertEqual(resp_csv.status_code, 200)
        self.assertIn('text/csv', resp_csv['Content-Type'])

    def test_report_cashier_allowed(self):
        self.client.force_login(self.cashier)
        resp = self.client.get(reverse('analytics:report'))
        self.assertEqual(resp.status_code, 200)

    def test_report_with_paid_transaction(self):
        user = _make_user('csh2', 'CASHIER')
        tx = Transaction.objects.create(cashier=user, grand_total=100000,
                                        payment_status='PAID')
        self.client.force_login(self.admin)
        resp = self.client.get(reverse('analytics:report'))
        self.assertContains(resp, tx.transaction_number)

    def test_report_csv_export(self):
        user = _make_user('csh3', 'CASHIER')
        tx = Transaction.objects.create(cashier=user, grand_total=50000,
                                        payment_status='PAID')
        self.client.force_login(self.admin)
        resp = self.client.get(reverse('analytics:report') + '?format=csv')
        self.assertEqual(resp.status_code, 200)
        self.assertIn('text/csv', resp['Content-Type'])
        self.assertIn(tx.transaction_number.encode(), resp.content)
