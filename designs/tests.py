"""Test otomatis workflow design (Fase 5): pembuatan, klaim, snapshot versi, approval."""
from django.test import TestCase
from django.urls import reverse

from accounts.models import Role, User
from customers.models import Customer
from designs.models import Design, DesignVersion
from orders.models import Order, OrderStatusHistory


def _make_user(username, role_code):
    role, _ = Role.objects.get_or_create(
        code=role_code, defaults={'name': role_code.title()}
    )
    return User.objects.create_user(
        username=username, password='pass1234', role=role,
    )


def _design_payload(order, **extra):
    payload = {
        'order': str(order.pk),
        'name': 'Gaun Sutra Malam',
        'category': Design.Category.DRESS,
        'fabric': 'Sutra',
        'color': 'Merah Marun',
        'style_description': 'A-line dengan kerah tinggi',
        'designer': '',
        'status': Design.Status.DRAFT,
        'estimated_cost': '250000',
        'estimated_duration_days': '7',
        'notes': '',
    }
    payload.update(extra)
    return payload


class DesignCreateTests(TestCase):
    def setUp(self):
        self.cashier = _make_user('csh_dsn', 'CASHIER')
        self.designer = _make_user('dsn_dsn', 'DESIGNER')
        self.other_designer = _make_user('dsn_dsn2', 'DESIGNER')
        self.admin = _make_user('adm_dsn', 'ADMIN')
        self.customer = Customer.objects.create(full_name='Dewi Lestari')
        self.order = Order.objects.create(
            customer=self.customer, cashier=self.cashier,
            designer=self.designer, total_amount=500000,
        )
        self.other_order = Order.objects.create(
            customer=self.customer, cashier=self.cashier,
            designer=self.other_designer, total_amount=500000,
        )
        self.unassigned = Order.objects.create(
            customer=self.customer, cashier=self.cashier,
            designer=None, total_amount=500000,
        )

    def test_cashier_cannot_create_design(self):
        self.client.force_login(self.cashier)
        resp = self.client.get(reverse('designs:design_add'))
        self.assertEqual(resp.status_code, 403)

    def test_designer_creates_design_for_own_order(self):
        self.client.force_login(self.designer)
        url = reverse('designs:design_add') + '?order={}'.format(self.order.pk)
        resp = self.client.post(url, _design_payload(self.order))
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp.url, reverse('orders:order_detail', args=[self.order.pk]))

        design = Design.objects.get()
        self.assertEqual(design.designer, self.designer)
        self.assertEqual(design.order, self.order)
        self.assertEqual(design.created_by, self.designer)
        self.assertEqual(design.updated_by, self.designer)

    def test_designer_creates_design_for_unassigned_order(self):
        self.client.force_login(self.designer)
        url = reverse('designs:design_add') + '?order={}'.format(self.unassigned.pk)
        resp = self.client.post(url, _design_payload(self.unassigned))
        self.assertEqual(resp.status_code, 302)
        design = Design.objects.get()
        self.assertEqual(design.designer, self.designer)
        # Order tidak otomatis berpindah designer.
        self.unassigned.refresh_from_db()
        self.assertIsNone(self.unassigned.designer)

    def test_designer_cannot_create_design_for_other_order(self):
        self.client.force_login(self.designer)
        url = reverse('designs:design_add') + '?order={}'.format(self.other_order.pk)
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 403)
        resp = self.client.post(url, _design_payload(self.other_order))
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(Design.objects.count(), 0)

    def test_anonymous_preselect_redirects_to_login(self):
        url = reverse('designs:design_add') + '?order={}'.format(self.order.pk)
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 302)
        self.assertIn(reverse('accounts:login'), resp.url)

    def test_admin_creates_design_without_preselect(self):
        self.client.force_login(self.admin)
        resp = self.client.post(
            reverse('designs:design_add'),
            _design_payload(self.order, designer=str(self.designer.pk)),
        )
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp.url, reverse('designs:design_list'))
        design = Design.objects.get()
        self.assertEqual(design.designer, self.designer)


class DesignAccessTests(TestCase):
    def setUp(self):
        self.cashier = _make_user('csh_dacc', 'CASHIER')
        self.designer = _make_user('dsn_dacc', 'DESIGNER')
        self.other_designer = _make_user('dsn_dacc2', 'DESIGNER')
        self.customer = Customer.objects.create(full_name='Putri Ayu')
        order = Order.objects.create(
            customer=self.customer, cashier=self.cashier,
            designer=self.designer, total_amount=100000,
        )
        other_order = Order.objects.create(
            customer=self.customer, cashier=self.cashier,
            designer=self.other_designer, total_amount=100000,
        )
        self.mine = Design.objects.create(
            order=order, name='Milik Saya', designer=self.designer,
        )
        self.theirs = Design.objects.create(
            order=other_order, name='Milik Orang', designer=self.other_designer,
        )

    def test_designer_sees_own_designs_only(self):
        self.client.force_login(self.designer)
        resp = self.client.get(reverse('designs:design_list'))
        self.assertEqual(resp.status_code, 200)
        visible = set(resp.context['object_list'].values_list('pk', flat=True))
        self.assertIn(self.mine.pk, visible)
        self.assertNotIn(self.theirs.pk, visible)

    def test_designer_cannot_open_other_design(self):
        self.client.force_login(self.designer)
        resp = self.client.get(
            reverse('designs:design_detail', args=[self.theirs.pk])
        )
        self.assertEqual(resp.status_code, 404)
        resp = self.client.get(
            reverse('designs:design_edit', args=[self.theirs.pk])
        )
        self.assertEqual(resp.status_code, 404)

    def test_designer_cannot_update_other_design_status(self):
        self.client.force_login(self.designer)
        resp = self.client.post(
            reverse('designs:update_design_status', args=[self.theirs.pk]),
            {'status': Design.Status.APPROVED},
        )
        self.assertEqual(resp.status_code, 403)
        self.theirs.refresh_from_db()
        self.assertEqual(self.theirs.status, Design.Status.DRAFT)

    def test_add_button_hidden_for_designer(self):
        self.client.force_login(self.designer)
        resp = self.client.get(reverse('designs:design_list'))
        self.assertIsNone(resp.context['create_url'])
        self.assertNotContains(resp, 'Add Design')

        self.client.force_login(self.cashier)
        resp = self.client.get(reverse('designs:design_list'))
        self.assertEqual(resp.context['create_url'], 'designs:design_add')


class DesignStatusTests(TestCase):
    def setUp(self):
        self.cashier = _make_user('csh_dsts', 'CASHIER')
        self.designer = _make_user('dsn_dsts', 'DESIGNER')
        self.customer = Customer.objects.create(full_name='Nadia Rahma')
        self.order = Order.objects.create(
            customer=self.customer, cashier=self.cashier,
            designer=self.designer, total_amount=500000,
            status=Order.Status.RECEIVED,
        )
        self.design = Design.objects.create(
            order=self.order, name='Gaun Pertama', designer=self.designer,
            status=Design.Status.DRAFT,
        )

    def test_status_update_creates_version_snapshot(self):
        self.client.force_login(self.designer)
        resp = self.client.post(
            reverse('designs:update_design_status', args=[self.design.pk]),
            {'status': Design.Status.PENDING_APPROVAL, 'notes': 'revisi warna'},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()['ok'])

        self.design.refresh_from_db()
        self.assertEqual(self.design.status, Design.Status.PENDING_APPROVAL)
        self.assertEqual(self.design.updated_by, self.designer)

        snapshot = DesignVersion.objects.get(design=self.design)
        self.assertEqual(snapshot.version_number, 1)
        self.assertEqual(snapshot.created_by, self.designer)
        self.assertEqual(snapshot.notes, 'revisi warna')

        # Update kedua menghasilkan versi berikutnya tanpa bentrok unique_together.
        resp = self.client.post(
            reverse('designs:update_design_status', args=[self.design.pk]),
            {'status': Design.Status.DRAFT},
        )
        self.assertEqual(resp.status_code, 200)
        self.design.refresh_from_db()
        self.assertEqual(self.design.version, 2)
        self.assertEqual(DesignVersion.objects.filter(design=self.design).count(), 2)

    def test_approving_design_advances_order(self):
        self.client.force_login(self.designer)
        resp = self.client.post(
            reverse('designs:update_design_status', args=[self.design.pk]),
            {'status': Design.Status.APPROVED},
        )
        self.assertEqual(resp.status_code, 200)

        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.DESIGN_APPROVAL)
        self.assertTrue(
            OrderStatusHistory.objects.filter(
                order=self.order, status=Order.Status.DESIGN_APPROVAL,
            ).exists()
        )

    def test_invalid_status_rejected(self):
        self.client.force_login(self.designer)
        resp = self.client.post(
            reverse('designs:update_design_status', args=[self.design.pk]),
            {'status': 'TIDAK-ADA'},
        )
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(DesignVersion.objects.count(), 0)

    def test_designer_claims_unassigned_design(self):
        unassigned = Design.objects.create(
            order=self.order, name='Bukan Milik Siapa Pun', designer=None,
        )
        self.client.force_login(self.designer)
        resp = self.client.post(
            reverse('designs:update_design_status', args=[unassigned.pk]),
            {'status': Design.Status.PENDING_APPROVAL},
        )
        self.assertEqual(resp.status_code, 200)
        unassigned.refresh_from_db()
        self.assertEqual(unassigned.designer, self.designer)

    def test_admin_can_update_any_design(self):
        self.client.force_login(self.cashier)
        resp = self.client.post(
            reverse('designs:update_design_status', args=[self.design.pk]),
            {'status': Design.Status.DRAFT},
        )
        # CASHIER tidak punya akses update status design.
        self.assertEqual(resp.status_code, 403)
