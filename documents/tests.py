"""Smoke tests untuk modul documents & global search (Phase 6)."""
from django.test import TestCase
from django.urls import reverse

from accounts.models import Role, User
from sales.models import Transaction


def _make_user(username, role_code):
    role, _ = Role.objects.get_or_create(
        code=role_code, defaults={'name': role_code.title()}
    )
    return User.objects.create_user(
        username=username, password='pass1234', role=role,
    )


class DocumentViewTests(TestCase):
    def setUp(self):
        self.admin = _make_user('adm3', 'ADMIN')
        self.cashier = _make_user('csh4', 'CASHIER')
        self.designer = _make_user('dsn3', 'DESIGNER')
        self.tx = Transaction.objects.create(
            cashier=self.cashier, grand_total=75000, payment_status='PAID',
        )

    def test_documents_require_login(self):
        resp = self.client.get(reverse('documents:index'))
        self.assertEqual(resp.status_code, 302)

    def test_documents_render_for_all_roles(self):
        for user in (self.admin, self.cashier, self.designer):
            self.client.force_login(user)
            resp = self.client.get(reverse('documents:index'))
            self.assertEqual(resp.status_code, 200, user.username)
            self.assertContains(resp, self.tx.transaction_number)

    def test_documents_search(self):
        self.client.force_login(self.admin)
        resp = self.client.get(reverse('documents:index') + '?q=NOTEXIST')
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Tidak ada dokumen')

    def test_media_serve_blocks_traversal(self):
        self.client.force_login(self.admin)
        resp = self.client.get(
            reverse('documents:serve', args=['../config/settings.py'])
        )
        self.assertEqual(resp.status_code, 404)


class GlobalSearchTests(TestCase):
    def setUp(self):
        self.admin = _make_user('adm4', 'ADMIN')
        self.cashier = _make_user('csh5', 'CASHIER')
        self.designer = _make_user('dsn4', 'DESIGNER')

    def test_search_requires_login(self):
        resp = self.client.get(reverse('core:search'))
        self.assertEqual(resp.status_code, 302)

    def test_search_needs_min_length(self):
        self.client.force_login(self.admin)
        resp = self.client.get(reverse('core:search') + '?q=a')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.context['results'], {})

    def test_search_finds_transaction(self):
        tx = Transaction.objects.create(
            cashier=self.cashier, grand_total=1000, payment_status='PAID',
        )
        self.client.force_login(self.cashier)
        resp = self.client.get(
            reverse('core:search') + '?q={}'.format(tx.transaction_number)
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, tx.transaction_number)

    def test_designer_cannot_search_transactions(self):
        tx = Transaction.objects.create(
            cashier=self.cashier, grand_total=1000, payment_status='PAID',
        )
        self.client.force_login(self.designer)
        resp = self.client.get(
            reverse('core:search') + '?q={}'.format(tx.transaction_number)
        )
        self.assertEqual(resp.status_code, 200)
        self.assertNotIn('Transaksi', resp.context['results'])
