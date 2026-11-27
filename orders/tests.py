"""Test otomatis workflow custom order (Fase 5): akses, klaim, dan status history."""
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from accounts.models import Role, User
from customers.models import Customer
from notifications.models import Notification
from orders.models import Order, OrderStatusHistory


def _make_user(username, role_code):
    role, _ = Role.objects.get_or_create(
        code=role_code, defaults={'name': role_code.title()}
    )
    return User.objects.create_user(
        username=username, password='pass1234', role=role,
    )


def _order_payload(customer, **extra):
    payload = {
        'customer': str(customer.pk),
        'designer': '',
        'status': Order.Status.RECEIVED,
        'required_date': '',
        'description': 'Gaun pesta custom',
        'total_amount': '500000',
        'dp_amount': '100000',
        'notes': '',
    }
    payload.update(extra)
    return payload


class OrderCreateTests(TestCase):
    def setUp(self):
        self.admin = _make_user('adm_ord', 'ADMIN')
        self.cashier = _make_user('csh_ord', 'CASHIER')
        self.designer = _make_user('dsn_ord', 'DESIGNER')
        self.customer = Customer.objects.create(full_name='Rina Wijaya')

    def test_order_requires_login(self):
        resp = self.client.get(reverse('orders:order_add'))
        self.assertEqual(resp.status_code, 302)

    def test_cashier_creates_order_without_designer(self):
        self.client.force_login(self.cashier)
        resp = self.client.post(
            reverse('orders:order_add'), _order_payload(self.customer),
        )
        self.assertEqual(resp.status_code, 302)

        order = Order.objects.get()
        self.assertIsNone(order.designer)
        self.assertEqual(order.cashier, self.cashier)
        self.assertEqual(order.created_by, self.cashier)
        self.assertEqual(order.updated_by, self.cashier)
        self.assertTrue(resp.url.endswith('/orders/{}/'.format(order.pk)))

    def test_designer_creates_order_auto_assigned(self):
        # Designer dapat membuat order; designer field terisi otomatis.
        self.client.force_login(self.designer)
        resp = self.client.get(reverse('orders:order_add'))
        self.assertEqual(resp.status_code, 200)

        resp = self.client.post(
            reverse('orders:order_add'), _order_payload(self.customer),
        )
        self.assertEqual(resp.status_code, 302)
        order = Order.objects.get()
        self.assertEqual(order.designer, self.designer)
        self.assertEqual(order.cashier, self.designer)

    def test_order_create_notifies_designer_and_admin(self):
        self.client.force_login(self.cashier)
        self.client.post(
            reverse('orders:order_add'),
            _order_payload(self.customer, designer=str(self.designer.pk)),
        )
        self.assertTrue(
            Notification.objects.filter(recipient=self.designer).exists()
        )
        self.assertTrue(
            Notification.objects.filter(role_code='ADMIN').exists()
        )

    def test_order_number_generated(self):
        self.client.force_login(self.cashier)
        self.client.post(reverse('orders:order_add'), _order_payload(self.customer))
        self.client.post(reverse('orders:order_add'), _order_payload(self.customer))
        numbers = list(Order.objects.values_list('order_number', flat=True))
        self.assertEqual(len(numbers), 2)
        self.assertEqual(len(set(numbers)), 2)
        self.assertTrue(all(n.startswith('ORD-') for n in numbers))


class OrderAccessTests(TestCase):
    def setUp(self):
        self.cashier = _make_user('csh_acc', 'CASHIER')
        self.designer = _make_user('dsn_acc', 'DESIGNER')
        self.other_designer = _make_user('dsn_acc2', 'DESIGNER')
        self.customer = Customer.objects.create(full_name='Andi Putra')
        self.mine = Order.objects.create(
            customer=self.customer, cashier=self.cashier,
            designer=self.designer, total_amount=100000,
        )
        self.theirs = Order.objects.create(
            customer=self.customer, cashier=self.cashier,
            designer=self.other_designer, total_amount=200000,
        )
        self.unassigned = Order.objects.create(
            customer=self.customer, cashier=self.cashier,
            designer=None, total_amount=300000,
        )

    def test_designer_sees_own_and_unassigned_only(self):
        self.client.force_login(self.designer)
        resp = self.client.get(reverse('orders:order_list'))
        self.assertEqual(resp.status_code, 200)
        visible = set(resp.context['object_list'].values_list('pk', flat=True))
        self.assertEqual(visible, {self.mine.pk, self.unassigned.pk})

    def test_cashier_sees_all_orders(self):
        self.client.force_login(self.cashier)
        resp = self.client.get(reverse('orders:order_list'))
        self.assertEqual(
            set(resp.context['object_list'].values_list('pk', flat=True)),
            {self.mine.pk, self.theirs.pk, self.unassigned.pk},
        )

    def test_designer_opens_own_and_unassigned_detail(self):
        self.client.force_login(self.designer)
        for order in (self.mine, self.unassigned):
            resp = self.client.get(
                reverse('orders:order_detail', args=[order.pk])
            )
            self.assertEqual(resp.status_code, 200, order.pk)

    def test_designer_cannot_open_other_designer_order(self):
        self.client.force_login(self.designer)
        resp = self.client.get(
            reverse('orders:order_detail', args=[self.theirs.pk])
        )
        self.assertEqual(resp.status_code, 404)
        resp = self.client.get(
            reverse('orders:order_edit', args=[self.theirs.pk])
        )
        self.assertEqual(resp.status_code, 404)

    def test_designer_cannot_edit_other_designer_order(self):
        self.client.force_login(self.designer)
        resp = self.client.post(
            reverse('orders:order_edit', args=[self.theirs.pk]),
            _order_payload(self.customer, total_amount='999999'),
        )
        self.assertEqual(resp.status_code, 404)
        self.theirs.refresh_from_db()
        self.assertEqual(self.theirs.total_amount, 200000)

    def test_add_button_hidden_for_designer_shown_for_cashier(self):
        self.client.force_login(self.designer)
        resp = self.client.get(reverse('orders:order_list'))
        self.assertIsNone(resp.context['create_url'])
        self.assertNotContains(resp, 'Add Order')

        self.client.force_login(self.cashier)
        resp = self.client.get(reverse('orders:order_list'))
        self.assertEqual(resp.context['create_url'], 'orders:order_add')
        self.assertContains(resp, 'Add Order')

    def test_order_list_search(self):
        self.client.force_login(self.cashier)
        resp = self.client.get(
            reverse('orders:order_list') + '?q={}'.format(self.theirs.order_number),
        )
        self.assertEqual(
            list(resp.context['object_list'].values_list('pk', flat=True)),
            [self.theirs.pk],
        )


class OrderStatusTests(TestCase):
    def setUp(self):
        self.cashier = _make_user('csh_sts', 'CASHIER')
        self.designer = _make_user('dsn_sts', 'DESIGNER')
        self.other_designer = _make_user('dsn_sts2', 'DESIGNER')
        self.customer = Customer.objects.create(full_name='Maya Sari')
        self.order = Order.objects.create(
            customer=self.customer, cashier=self.cashier,
            designer=self.designer, total_amount=500000,
        )
        self.unassigned = Order.objects.create(
            customer=self.customer, cashier=self.cashier,
            designer=None, total_amount=500000,
        )

    def test_update_status_requires_login(self):
        resp = self.client.post(
            reverse('orders:update_order_status', args=[self.order.pk]),
            {'status': Order.Status.MEASUREMENT},
        )
        self.assertEqual(resp.status_code, 302)

    def test_update_status_records_history(self):
        self.client.force_login(self.designer)
        resp = self.client.post(
            reverse('orders:update_order_status', args=[self.order.pk]),
            {'status': Order.Status.MEASUREMENT, 'notes': 'mulai ukur'},
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data['ok'])

        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.MEASUREMENT)
        self.assertEqual(self.order.updated_by, self.designer)

        history = OrderStatusHistory.objects.get(order=self.order)
        self.assertEqual(history.status, Order.Status.MEASUREMENT)
        self.assertEqual(history.changed_by, self.designer)
        self.assertIn('mulai ukur', history.notes)

    def test_update_status_rejects_invalid_value(self):
        self.client.force_login(self.designer)
        resp = self.client.post(
            reverse('orders:update_order_status', args=[self.order.pk]),
            {'status': 'TIDAK-ADA'},
        )
        self.assertEqual(resp.status_code, 400)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.RECEIVED)

    def test_designer_claims_unassigned_order(self):
        self.client.force_login(self.designer)
        resp = self.client.post(
            reverse('orders:update_order_status', args=[self.unassigned.pk]),
            {'status': Order.Status.MEASUREMENT},
        )
        self.assertEqual(resp.status_code, 200)
        self.unassigned.refresh_from_db()
        self.assertEqual(self.unassigned.designer, self.designer)

    def test_designer_cannot_update_other_designer_order(self):
        self.client.force_login(self.other_designer)
        resp = self.client.post(
            reverse('orders:update_order_status', args=[self.order.pk]),
            {'status': Order.Status.DESIGNING},
        )
        self.assertEqual(resp.status_code, 403)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.RECEIVED)

    def test_designer_edit_keeps_assignment(self):
        self.client.force_login(self.designer)
        resp = self.client.post(
            reverse('orders:order_edit', args=[self.order.pk]),
            _order_payload(
                self.customer,
                total_amount='750000',
                description='Ubah deskripsi',
            ),
        )
        self.assertEqual(resp.status_code, 302)
        self.order.refresh_from_db()
        self.assertEqual(self.order.total_amount, Decimal('750000'))
        self.assertEqual(self.order.designer, self.designer)
        self.assertEqual(self.order.updated_by, self.designer)
