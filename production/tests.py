"""Test otomatis production (Fase 5): progress, material request/usage, QC, fitting."""
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from accounts.models import Role, User
from customers.models import Customer
from inventory.models import Material, StockMovement
from orders.models import Order
from production.models import (
    Fitting, MaterialRequest, MaterialUsage, Production, QualityControl,
)


def _make_user(username, role_code):
    role, _ = Role.objects.get_or_create(
        code=role_code, defaults={'name': role_code.title()}
    )
    return User.objects.create_user(
        username=username, password='pass1234', role=role,
    )


def _make_material(stock=100, name='Kain Sutra'):
    return Material.objects.create(
        name=name, category=Material.Category.RAW_MATERIAL,
        unit=Material.Unit.METER, stock_quantity=Decimal(stock),
        min_stock=Decimal('5'), purchase_price=Decimal('50000'),
    )


class ProductionAccessTests(TestCase):
    def setUp(self):
        self.admin = _make_user('adm_prd', 'ADMIN')
        self.cashier = _make_user('csh_prd', 'CASHIER')
        self.designer = _make_user('dsn_prd', 'DESIGNER')
        self.other_designer = _make_user('dsn_prd2', 'DESIGNER')
        self.customer = Customer.objects.create(full_name='Ratna Dewi')
        self.order = Order.objects.create(
            customer=self.customer, cashier=self.cashier,
            designer=self.designer, total_amount=500000,
        )
        self.other_order = Order.objects.create(
            customer=self.customer, cashier=self.cashier,
            designer=self.other_designer, total_amount=500000,
        )
        self.mine = Production.objects.create(
            order=self.order, designer=self.designer,
        )
        self.theirs = Production.objects.create(
            order=self.other_order, designer=self.other_designer,
        )
        self.unassigned = Production.objects.create(
            order=self.order, designer=None,
        )

    def test_cashier_cannot_open_production(self):
        self.client.force_login(self.cashier)
        for url in (reverse('production:production_list'),
                    reverse('production:production_detail', args=[self.mine.pk]),
                    reverse('production:material_request_list'),
                    reverse('production:qc_list'),
                    reverse('production:fitting_list')):
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 403, url)

    def test_designer_sees_own_and_unassigned(self):
        self.client.force_login(self.designer)
        resp = self.client.get(reverse('production:production_list'))
        self.assertEqual(resp.status_code, 200)
        visible = set(resp.context['object_list'].values_list('pk', flat=True))
        self.assertEqual(visible, {self.mine.pk, self.unassigned.pk})

    def test_designer_cannot_open_other_production(self):
        self.client.force_login(self.designer)
        resp = self.client.get(
            reverse('production:production_detail', args=[self.theirs.pk])
        )
        self.assertEqual(resp.status_code, 404)

    def test_add_button_hidden_for_designer(self):
        self.client.force_login(self.designer)
        resp = self.client.get(reverse('production:production_list'))
        self.assertIsNone(resp.context['create_url'])
        self.assertNotContains(resp, 'Add Production')


class ProductionUpdateTests(TestCase):
    def setUp(self):
        self.admin = _make_user('adm_pupd', 'ADMIN')
        self.cashier = _make_user('csh_pupd', 'CASHIER')
        self.designer = _make_user('dsn_pupd', 'DESIGNER')
        self.other_designer = _make_user('dsn_pupd2', 'DESIGNER')
        self.customer = Customer.objects.create(full_name='Lina Marlina')
        self.order = Order.objects.create(
            customer=self.customer, cashier=self.cashier,
            designer=self.designer, total_amount=500000,
        )
        self.production = Production.objects.create(
            order=self.order, designer=self.designer,
            status=Production.Status.PLANNED, progress=0,
        )
        self.unassigned = Production.objects.create(
            order=self.order, designer=None,
        )

    def test_update_progress(self):
        self.client.force_login(self.admin)
        resp = self.client.post(
            reverse('production:production_update', args=[self.production.pk]),
            {'progress': '45', 'status': Production.Status.IN_PROGRESS,
             'notes': 'mulai menjahit'},
        )
        self.assertEqual(resp.status_code, 200)
        self.production.refresh_from_db()
        self.assertEqual(self.production.progress, 45)
        self.assertEqual(self.production.status, Production.Status.IN_PROGRESS)
        self.assertIn('mulai menjahit', self.production.notes)
        self.assertEqual(self.production.updated_by, self.admin)

    def test_completed_sets_actual_completion(self):
        self.client.force_login(self.admin)
        resp = self.client.post(
            reverse('production:production_update', args=[self.production.pk]),
            {'progress': '100', 'status': Production.Status.COMPLETED},
        )
        self.assertEqual(resp.status_code, 200)
        self.production.refresh_from_db()
        self.assertIsNotNone(self.production.actual_completion)

    def test_invalid_progress_rejected(self):
        self.client.force_login(self.admin)
        url = reverse('production:production_update', args=[self.production.pk])
        for bad in ('abc', '-5', '150'):
            resp = self.client.post(
                url, {'progress': bad, 'status': Production.Status.IN_PROGRESS},
            )
            self.assertEqual(resp.status_code, 400, bad)
        resp = self.client.post(
            url, {'progress': '10', 'status': 'TIDAK-ADA'},
        )
        self.assertEqual(resp.status_code, 400)

    def test_designer_claims_unassigned_production(self):
        self.client.force_login(self.designer)
        resp = self.client.post(
            reverse('production:production_update', args=[self.unassigned.pk]),
            {'progress': '10', 'status': Production.Status.IN_PROGRESS},
        )
        self.assertEqual(resp.status_code, 200)
        self.unassigned.refresh_from_db()
        self.assertEqual(self.unassigned.designer, self.designer)

    def test_designer_cannot_update_other_production(self):
        other = Production.objects.create(
            order=Order.objects.create(
                customer=Customer.objects.create(full_name='Orang Lain'),
                cashier=self.cashier, designer=self.other_designer,
            ),
            designer=self.other_designer,
        )
        self.client.force_login(self.designer)
        resp = self.client.post(
            reverse('production:production_update', args=[other.pk]),
            {'progress': '99', 'status': Production.Status.COMPLETED},
        )
        self.assertEqual(resp.status_code, 403)
        other.refresh_from_db()
        self.assertEqual(other.progress, 0)

    def test_cashier_cannot_update_production(self):
        self.client.force_login(self.cashier)
        resp = self.client.post(
            reverse('production:production_update', args=[self.production.pk]),
            {'progress': '10', 'status': Production.Status.IN_PROGRESS},
        )
        self.assertEqual(resp.status_code, 403)


class MaterialRequestTests(TestCase):
    def setUp(self):
        self.admin = _make_user('adm_mrq', 'ADMIN')
        self.cashier = _make_user('csh_mrq', 'CASHIER')
        self.designer = _make_user('dsn_mrq', 'DESIGNER')
        self.other_designer = _make_user('dsn_mrq2', 'DESIGNER')
        self.customer = Customer.objects.create(full_name='Tuti Handayani')
        self.order = Order.objects.create(
            customer=self.customer, cashier=self.cashier,
            designer=self.designer, total_amount=500000,
        )
        self.production = Production.objects.create(
            order=self.order, designer=self.designer,
        )
        self.other_production = Production.objects.create(
            order=Order.objects.create(
                customer=self.customer, cashier=self.cashier,
                designer=self.other_designer, total_amount=500000,
            ),
            designer=self.other_designer,
        )
        self.material = _make_material(stock=100)
        self.client.force_login(self.designer)

    def _create_request(self, production, quantity=10):
        url = reverse('production:material_request_add') + '?production={}'.format(
            production.pk
        )
        return self.client.post(url, {
            'production': str(production.pk),
            'material': str(self.material.pk),
            'quantity': str(quantity),
            'notes': 'butuh untuk produksi',
        })

    def test_designer_requests_material_for_own_production(self):
        resp = self._create_request(self.production)
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(
            resp.url,
            reverse('production:production_detail', args=[self.production.pk]),
        )
        req = MaterialRequest.objects.get()
        self.assertEqual(req.status, MaterialRequest.Status.PENDING)
        self.assertEqual(req.requested_by, self.designer)
        self.assertEqual(req.production, self.production)
        self.assertEqual(req.created_by, self.designer)

    def test_new_request_notifies_admin(self):
        self._create_request(self.production)
        from notifications.models import Notification
        self.assertTrue(Notification.objects.filter(role_code='ADMIN').exists())

    def test_designer_cannot_request_for_other_production(self):
        resp = self._create_request(self.other_production)
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(MaterialRequest.objects.count(), 0)

    def test_cashier_cannot_create_material_request(self):
        self.client.force_login(self.cashier)
        url = reverse('production:material_request_add')
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 403)

    def test_fulfill_reduces_stock_and_writes_ledger(self):
        self.client.force_login(self.admin)
        self._create_request(self.production)
        req = MaterialRequest.objects.get()

        url = reverse('production:material_request_action', args=[req.pk])
        resp = self.client.post(url, {'action': 'approve'})
        self.assertEqual(resp.status_code, 200)
        req.refresh_from_db()
        self.assertEqual(req.status, MaterialRequest.Status.APPROVED)
        self.assertEqual(req.approved_by, self.admin)

        resp = self.client.post(url, {'action': 'fulfill'})
        self.assertEqual(resp.status_code, 200)
        req.refresh_from_db()
        self.material.refresh_from_db()
        self.assertEqual(req.status, MaterialRequest.Status.FULFILLED)
        self.assertEqual(self.material.stock_quantity, Decimal('90.000'))

        movement = StockMovement.objects.get()
        self.assertEqual(movement.movement_type, StockMovement.MovementType.PRODUCTION_USAGE)
        self.assertEqual(movement.previous_stock, Decimal('100.000'))
        self.assertEqual(movement.new_stock, Decimal('90.000'))
        self.assertEqual(movement.reference, req.request_id)

    def test_reject_keeps_stock(self):
        self.client.force_login(self.admin)
        self._create_request(self.production)
        req = MaterialRequest.objects.get()
        resp = self.client.post(
            reverse('production:material_request_action', args=[req.pk]),
            {'action': 'reject'},
        )
        self.assertEqual(resp.status_code, 200)
        req.refresh_from_db()
        self.material.refresh_from_db()
        self.assertEqual(req.status, MaterialRequest.Status.REJECTED)
        self.assertEqual(self.material.stock_quantity, Decimal('100.000'))

    def test_fulfill_insufficient_stock_rejected(self):
        self.client.force_login(self.admin)
        self._create_request(self.production, quantity=500)
        req = MaterialRequest.objects.get()
        resp = self.client.post(
            reverse('production:material_request_action', args=[req.pk]),
            {'action': 'fulfill'},
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn('Insufficient material stock', resp.json()['error'])
        req.refresh_from_db()
        self.material.refresh_from_db()
        self.assertEqual(req.status, MaterialRequest.Status.PENDING)
        self.assertEqual(self.material.stock_quantity, Decimal('100.000'))

    def test_action_notifies_requester(self):
        # Dibuat oleh designer (login awal), diproses oleh admin.
        self._create_request(self.production)
        req = MaterialRequest.objects.get()
        self.assertEqual(req.requested_by, self.designer)

        self.client.force_login(self.admin)
        self.client.post(
            reverse('production:material_request_action', args=[req.pk]),
            {'action': 'approve'},
        )
        from notifications.models import Notification
        self.assertTrue(
            Notification.objects.filter(recipient=self.designer).exists()
        )

    def test_designer_cannot_act_on_other_production_request(self):
        self._create_request(self.production)
        req = MaterialRequest.objects.get()
        req.production = self.other_production
        req.save(update_fields=['production', 'updated_at'])

        self.client.force_login(self.designer)
        resp = self.client.post(
            reverse('production:material_request_action', args=[req.pk]),
            {'action': 'approve'},
        )
        self.assertEqual(resp.status_code, 403)

    def test_invalid_action_rejected(self):
        self.client.force_login(self.admin)
        self._create_request(self.production)
        req = MaterialRequest.objects.get()
        resp = self.client.post(
            reverse('production:material_request_action', args=[req.pk]),
            {'action': 'melipat'},
        )
        self.assertEqual(resp.status_code, 400)


class MaterialUsageTests(TestCase):
    def setUp(self):
        self.admin = _make_user('adm_mus', 'ADMIN')
        self.cashier = _make_user('csh_mus', 'CASHIER')
        self.designer = _make_user('dsn_mus', 'DESIGNER')
        self.other_designer = _make_user('dsn_mus2', 'DESIGNER')
        self.customer = Customer.objects.create(full_name='Wulan Sari')
        self.order = Order.objects.create(
            customer=self.customer, cashier=self.cashier,
            designer=self.designer, total_amount=500000,
        )
        self.production = Production.objects.create(
            order=self.order, designer=self.designer,
        )
        self.material = _make_material(stock=50, name='Benang Sutra')

    def _post_usage(self, production, quantity):
        return self.client.post(
            reverse('production:material_usage_add') + '?production={}'.format(production.pk),
            {
                'production': str(production.pk),
                'material': str(self.material.pk),
                'material_request': '',
                'quantity_used': str(quantity),
                'notes': 'dipakai untuk jahit',
            },
        )

    def test_admin_records_usage_and_stock_drops(self):
        self.client.force_login(self.admin)
        resp = self._post_usage(self.production, 12)
        self.assertEqual(resp.status_code, 302)
        self.material.refresh_from_db()
        self.assertEqual(self.material.stock_quantity, Decimal('38.000'))
        self.assertEqual(MaterialUsage.objects.count(), 1)

        movement = StockMovement.objects.get()
        self.assertEqual(movement.movement_type, StockMovement.MovementType.PRODUCTION_USAGE)
        self.assertEqual(movement.reference, self.production.production_id)

    def test_insufficient_stock_keeps_inventory(self):
        self.client.force_login(self.admin)
        resp = self._post_usage(self.production, 999)
        # Form tidak valid → halaman form dirender ulang, stok tidak berubah.
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(MaterialUsage.objects.count(), 0)
        self.material.refresh_from_db()
        self.assertEqual(self.material.stock_quantity, Decimal('50.000'))
        self.assertEqual(StockMovement.objects.count(), 0)

    def test_designer_records_usage_for_own_production(self):
        self.client.force_login(self.designer)
        resp = self._post_usage(self.production, 5)
        self.assertEqual(resp.status_code, 302)
        self.material.refresh_from_db()
        self.assertEqual(self.material.stock_quantity, Decimal('45.000'))

    def test_designer_cannot_record_usage_for_other_production(self):
        other = Production.objects.create(
            order=Order.objects.create(
                customer=self.customer, cashier=self.cashier,
                designer=self.other_designer, total_amount=100000,
            ),
            designer=self.other_designer,
        )
        self.client.force_login(self.designer)
        resp = self._post_usage(other, 5)
        self.assertEqual(resp.status_code, 403)
        self.material.refresh_from_db()
        self.assertEqual(self.material.stock_quantity, Decimal('50.000'))

    def test_cashier_cannot_record_usage(self):
        self.client.force_login(self.cashier)
        resp = self._post_usage(self.production, 5)
        self.assertEqual(resp.status_code, 403)


class QualityControlTests(TestCase):
    CHECKS = [
        'stitching_quality', 'size_accuracy', 'fabric_quality',
        'color_consistency', 'design_conformity', 'cleanliness',
        'final_appearance',
    ]

    def setUp(self):
        self.admin = _make_user('adm_qc', 'ADMIN')
        self.cashier = _make_user('csh_qc', 'CASHIER')
        self.designer = _make_user('dsn_qc', 'DESIGNER')
        self.other_designer = _make_user('dsn_qc2', 'DESIGNER')
        self.customer = Customer.objects.create(full_name='Sri Utami')
        self.order = Order.objects.create(
            customer=self.customer, cashier=self.cashier,
            designer=self.designer, total_amount=500000,
        )
        self.other_order = Order.objects.create(
            customer=self.customer, cashier=self.cashier,
            designer=self.other_designer, total_amount=500000,
        )
        self.client.force_login(self.designer)

    def _payload(self, order, status, checks):
        data = {
            'order': str(order.pk),
            'status': status,
            'notes': 'cek jahitan',
            'qc_by': str(self.designer.pk),
        }
        for name in self.CHECKS:
            if name in checks:
                data[name] = 'on'
        return data

    def test_qc_passed_requires_all_checks(self):
        url = reverse('production:qc_add') + '?order={}'.format(self.order.pk)
        resp = self.client.post(
            url, self._payload(self.order, QualityControl.Status.PASSED,
                               self.CHECKS[:-1]),
        )
        # Form tidak valid → QC tidak dibuat.
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(QualityControl.objects.count(), 0)

    def test_qc_passed_with_all_checks(self):
        url = reverse('production:qc_add') + '?order={}'.format(self.order.pk)
        resp = self.client.post(
            url, self._payload(self.order, QualityControl.Status.PASSED, self.CHECKS),
        )
        self.assertEqual(resp.status_code, 302)

        qc = QualityControl.objects.get()
        self.assertEqual(qc.status, QualityControl.Status.PASSED)
        self.assertEqual(qc.qc_by, self.designer)
        self.assertIsNotNone(qc.qc_date)
        self.assertTrue(qc.all_checks_passed)

    def test_qc_failed_without_full_checklist(self):
        url = reverse('production:qc_add') + '?order={}'.format(self.order.pk)
        resp = self.client.post(
            url, self._payload(self.order, QualityControl.Status.FAILED, []),
        )
        self.assertEqual(resp.status_code, 302)
        qc = QualityControl.objects.get()
        self.assertEqual(qc.status, QualityControl.Status.FAILED)
        self.assertIsNone(qc.qc_date)

    def test_designer_cannot_qc_other_order(self):
        url = reverse('production:qc_add') + '?order={}'.format(self.other_order.pk)
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 403)
        resp = self.client.post(
            url, self._payload(self.other_order, QualityControl.Status.PENDING, []),
        )
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(QualityControl.objects.count(), 0)

    def test_cashier_cannot_create_qc(self):
        self.client.force_login(self.cashier)
        resp = self.client.get(reverse('production:qc_add'))
        self.assertEqual(resp.status_code, 403)


class FittingTests(TestCase):
    def setUp(self):
        self.admin = _make_user('adm_fit', 'ADMIN')
        self.cashier = _make_user('csh_fit', 'CASHIER')
        self.designer = _make_user('dsn_fit', 'DESIGNER')
        self.other_designer = _make_user('dsn_fit2', 'DESIGNER')
        self.customer = Customer.objects.create(full_name='Indah Permata')
        self.order = Order.objects.create(
            customer=self.customer, cashier=self.cashier,
            designer=self.designer, total_amount=500000,
        )
        self.other_order = Order.objects.create(
            customer=self.customer, cashier=self.cashier,
            designer=self.other_designer, total_amount=500000,
        )
        self.client.force_login(self.designer)

    def _payload(self, order):
        return {
            'order': str(order.pk),
            'customer': str(order.customer.pk),
            'scheduled_date': '2026-12-01 10:00:00',
            'fitting_date': '',
            'results': '',
            'alterations_required': '',
            'status': Fitting.Status.SCHEDULED,
        }

    def test_designer_schedules_fitting_for_own_order(self):
        url = reverse('production:fitting_add') + '?order={}'.format(self.order.pk)
        resp = self.client.post(url, self._payload(self.order))
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(
            resp.url,
            reverse('orders:order_detail', args=[self.order.pk]),
        )

        fitting = Fitting.objects.get()
        self.assertEqual(fitting.order, self.order)
        self.assertEqual(fitting.customer, self.customer)
        self.assertEqual(fitting.status, Fitting.Status.SCHEDULED)
        self.assertEqual(fitting.created_by, self.designer)

    def test_designer_cannot_schedule_fitting_for_other_order(self):
        url = reverse('production:fitting_add') + '?order={}'.format(self.other_order.pk)
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 403)
        resp = self.client.post(url, self._payload(self.other_order))
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(Fitting.objects.count(), 0)

    def test_fitting_requires_scheduled_date(self):
        url = reverse('production:fitting_add') + '?order={}'.format(self.order.pk)
        payload = self._payload(self.order)
        payload['scheduled_date'] = ''
        resp = self.client.post(url, payload)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(Fitting.objects.count(), 0)

    def test_admin_creates_fitting_without_preselect(self):
        self.client.force_login(self.admin)
        resp = self.client.post(
            reverse('production:fitting_add'), self._payload(self.order),
        )
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(Fitting.objects.count(), 1)

    def test_anonymous_preselect_redirects_to_login(self):
        self.client.logout()
        url = reverse('production:fitting_add') + '?order={}'.format(self.order.pk)
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 302)
        self.assertIn(reverse('accounts:login'), resp.url)
