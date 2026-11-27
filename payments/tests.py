"""Test otomatis pembayaran (Fase 4): POS Payment & pembayaran custom order (OrderPayment)."""
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from accounts.models import Role, User
from catalog.models import Category, Product, ProductVariant
from customers.models import Customer
from inventory.models import StockMovement
from notifications.models import Notification
from orders.models import Order
from payments.models import OrderPayment, Payment
from sales.models import Transaction


def _make_user(username, role_code):
    role, _ = Role.objects.get_or_create(
        code=role_code, defaults={'name': role_code.title()}
    )
    return User.objects.create_user(
        username=username, password='pass1234', role=role,
    )


def _make_variant(stock=10, price=100000, sku='VL-DRS-900'):
    category, _ = Category.objects.get_or_create(
        name='Dress', defaults={'slug': 'dress'},
    )
    product = Product.objects.create(
        sku=sku, name='Veloura Dress', category=category, selling_price=price,
    )
    return ProductVariant.objects.create(
        product=product, sku=sku + '-M', barcode='899' + sku + '-BC',
        size='M', color='Black', stock_quantity=stock,
    )


class PosPaymentTests(TestCase):
    """Record → confirm → void/refund pembayaran transaksi POS."""

    def setUp(self):
        self.admin = _make_user('adm_pay', 'ADMIN')
        self.cashier = _make_user('csh_pay', 'CASHIER')
        self.designer = _make_user('dsn_pay', 'DESIGNER')
        self.variant = _make_variant(stock=10, price=100000)
        self.client.force_login(self.cashier)

    def _checkout(self, quantity=2):
        """Buat transaksi PENDING lewat cart + checkout (tanpa pembayaran)."""
        resp = self.client.post(
            reverse('sales:cart_add'),
            {'variant_id': self.variant.pk, 'quantity': quantity},
        )
        self.assertEqual(resp.status_code, 200)
        resp = self.client.post(reverse('sales:checkout'), {'notes': 'POS sale'})
        self.assertEqual(resp.status_code, 200)
        return Transaction.objects.get()

    def _record(self, tx, amount, **extra):
        payload = {
            'amount': str(amount),
            'payment_type': 'FULL',
            'method': 'CASH',
            'due_date': '',
        }
        payload.update(extra)
        return self.client.post(
            reverse('payments:record_payment', args=[tx.pk]), payload,
        )

    def _confirm(self, payment):
        return self.client.post(
            reverse('payments:confirm_payment', args=[payment.pk]),
        )

    def _void(self, payment):
        return self.client.post(
            reverse('payments:void_payment', args=[payment.pk]),
        )

    def test_record_payment_creates_pending_and_notifies_admin(self):
        tx = self._checkout()
        resp = self._record(tx, 200000)
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()['ok'])

        payment = Payment.objects.get()
        self.assertEqual(payment.status, Payment.Status.PENDING)
        self.assertEqual(payment.amount, Decimal('200000'))
        self.assertEqual(payment.transaction, tx)

        self.assertTrue(
            Notification.objects.filter(role_code='ADMIN').exists(),
            'admin harus menerima notifikasi pembayaran menunggu konfirmasi',
        )

    def test_record_payment_rejects_invalid_amount(self):
        tx = self._checkout()
        resp = self._record(tx, 'bukan-angka')
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(Payment.objects.count(), 0)

    def test_record_payment_requires_login(self):
        tx = self._checkout()
        self.client.logout()
        resp = self._record(tx, 1000)
        self.assertEqual(resp.status_code, 302)

    def test_designer_cannot_touch_pos_payments(self):
        tx = self._checkout()
        payment = Payment.objects.create(
            transaction=tx, amount=Decimal('1000'), method='CASH',
        )
        self.client.force_login(self.designer)
        self.assertEqual(self._record(tx, 1000).status_code, 403)
        self.assertEqual(self._confirm(payment).status_code, 403)
        self.assertEqual(self._void(payment).status_code, 403)
        resp = self.client.get(reverse('payments:payment_list'))
        self.assertEqual(resp.status_code, 302)

    def test_confirm_full_payment_marks_paid_and_deducts_stock(self):
        tx = self._checkout(quantity=2)
        self._record(tx, 200000)
        resp = self._confirm(Payment.objects.get())
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()['ok'])

        tx.refresh_from_db()
        self.variant.refresh_from_db()
        self.assertEqual(tx.payment_status, Transaction.PaymentStatus.PAID)
        self.assertEqual(tx.status, Transaction.Status.COMPLETED)
        self.assertTrue(tx.stock_deducted)
        self.assertEqual(self.variant.stock_quantity, 8)

        movement = StockMovement.objects.get()
        self.assertEqual(movement.movement_type, StockMovement.MovementType.SALES)
        self.assertEqual(movement.previous_stock, 10)
        self.assertEqual(movement.new_stock, 8)

        payment = Payment.objects.get()
        self.assertEqual(payment.status, Payment.Status.CONFIRMED)
        self.assertEqual(payment.confirmed_by, self.cashier)
        self.assertIsNotNone(payment.confirmed_at)

    def test_partial_payment_then_full_payment(self):
        tx = self._checkout(quantity=2)  # grand total 200000

        self._record(tx, 50000)
        resp = self._confirm(Payment.objects.get())
        self.assertEqual(resp.status_code, 200)
        tx.refresh_from_db()
        self.assertEqual(tx.payment_status, Transaction.PaymentStatus.PARTIALLY_PAID)
        self.assertEqual(tx.status, Transaction.Status.PENDING)
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock_quantity, 10, 'stok belum dipotong')

        self._record(tx, 150000)
        resp = self._confirm(Payment.objects.order_by('-pk').first())
        self.assertEqual(resp.status_code, 200)
        tx.refresh_from_db()
        self.variant.refresh_from_db()
        self.assertEqual(tx.payment_status, Transaction.PaymentStatus.PAID)
        self.assertEqual(tx.status, Transaction.Status.COMPLETED)
        self.assertEqual(self.variant.stock_quantity, 8)

    def test_double_confirm_is_rejected(self):
        tx = self._checkout()
        self._record(tx, 200000)
        payment = Payment.objects.get()
        self.assertEqual(self._confirm(payment).status_code, 200)
        resp = self._confirm(payment)
        self.assertEqual(resp.status_code, 400)
        # Stok hanya dipotong sekali.
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock_quantity, 8)
        self.assertEqual(
            StockMovement.objects.filter(
                movement_type=StockMovement.MovementType.SALES
            ).count(),
            1,
        )

    def test_confirm_without_stock_is_rejected(self):
        tx = self._checkout(quantity=3)
        self._record(tx, 300000)
        # Stok menyusut setelah checkout (mis. dipakai transaksi lain).
        ProductVariant.objects.filter(pk=self.variant.pk).update(stock_quantity=1)

        resp = self._confirm(Payment.objects.get())
        self.assertEqual(resp.status_code, 400)
        self.assertIn('Insufficient stock', resp.json()['error'])

        tx.refresh_from_db()
        self.assertEqual(tx.status, Transaction.Status.PENDING)
        self.assertEqual(tx.payment_status, Transaction.PaymentStatus.UNPAID)
        self.assertFalse(tx.stock_deducted)
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock_quantity, 1)
        # Pembayaran tetap menunggu konfirmasi ulang.
        self.assertEqual(Payment.objects.get().status, Payment.Status.PENDING)

    def test_void_pending_payment(self):
        tx = self._checkout()
        self._record(tx, 200000)
        resp = self._void(Payment.objects.get())
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(Payment.objects.get().status, Payment.Status.FAILED)
        tx.refresh_from_db()
        self.assertEqual(tx.payment_status, Transaction.PaymentStatus.UNPAID)

    def test_void_confirmed_payment_refunds_and_restores_stock(self):
        tx = self._checkout(quantity=2)
        self._record(tx, 200000)
        payment = Payment.objects.get()
        self._confirm(payment)

        resp = self._void(payment)
        self.assertEqual(resp.status_code, 200)

        payment.refresh_from_db()
        tx.refresh_from_db()
        self.variant.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.REFUNDED)
        self.assertEqual(tx.payment_status, Transaction.PaymentStatus.UNPAID)
        self.assertEqual(tx.status, Transaction.Status.PENDING)
        self.assertFalse(tx.stock_deducted)
        self.assertEqual(self.variant.stock_quantity, 10)
        self.assertEqual(
            StockMovement.objects.filter(
                movement_type=StockMovement.MovementType.RETURN
            ).count(),
            1,
        )

    def test_void_unknown_payment(self):
        resp = self.client.post(reverse('payments:void_payment', args=[999999]))
        self.assertEqual(resp.status_code, 404)

    def test_payment_list_renders_for_cashier(self):
        tx = self._checkout()
        self._record(tx, 200000)
        resp = self.client.get(reverse('payments:payment_list'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, tx.transaction_number)

    def test_payment_list_filters_by_status(self):
        tx = self._checkout()
        self._record(tx, 200000)
        resp = self.client.get(reverse('payments:payment_list') + '?status=PENDING')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.context['payments']), 1)
        resp = self.client.get(reverse('payments:payment_list') + '?status=CONFIRMED')
        self.assertEqual(len(resp.context['payments']), 0)

    def test_transaction_payments_page(self):
        tx = self._checkout()
        self._record(tx, 200000)
        resp = self.client.get(
            reverse('payments:transaction_payments', args=[tx.pk]),
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.context['payments']), 1)

    def test_payment_detail_page(self):
        tx = self._checkout()
        self._record(tx, 200000)
        resp = self.client.get(
            reverse('payments:payment_detail', args=[Payment.objects.get().pk]),
        )
        self.assertEqual(resp.status_code, 200)


class OrderPaymentTests(TestCase):
    """Pembayaran custom order (DP/cicilan/lunas) + sinkronisasi dp_amount."""

    def setUp(self):
        self.admin = _make_user('adm_opay', 'ADMIN')
        self.cashier = _make_user('csh_opay', 'CASHIER')
        self.designer = _make_user('dsn_opay', 'DESIGNER')
        self.customer = Customer.objects.create(full_name='Siti Aminah')
        self.order = Order.objects.create(
            customer=self.customer, cashier=self.cashier,
            total_amount=Decimal('1000000'),
        )
        self.client.force_login(self.cashier)

    def _record(self, amount, **extra):
        payload = {
            'amount': str(amount),
            'payment_type': 'DP',
            'method': 'CASH',
            'due_date': '',
            'notes': 'DP awal',
        }
        payload.update(extra)
        return self.client.post(
            reverse('payments:record_order_payment', args=[self.order.pk]),
            payload,
        )

    def _confirm(self, payment):
        return self.client.post(
            reverse('payments:confirm_order_payment', args=[payment.pk]),
        )

    def _void(self, payment):
        return self.client.post(
            reverse('payments:void_order_payment', args=[payment.pk]),
        )

    def test_record_payment_is_pending_and_does_not_change_dp(self):
        resp = self._record(300000)
        self.assertEqual(resp.status_code, 302)
        payment = OrderPayment.objects.get()
        self.assertEqual(payment.status, OrderPayment.Status.PENDING)
        self.assertEqual(payment.order, self.order)

        self.order.refresh_from_db()
        self.assertEqual(self.order.dp_amount, Decimal('0'))

    def test_confirm_syncs_dp_and_balance(self):
        self._record(300000)
        payment = OrderPayment.objects.get()
        resp = self._confirm(payment)
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()['ok'])

        payment.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(payment.status, OrderPayment.Status.CONFIRMED)
        self.assertEqual(payment.confirmed_by, self.cashier)
        self.assertEqual(self.order.dp_amount, Decimal('300000'))
        self.assertEqual(self.order.remaining_balance, Decimal('700000'))

    def test_multiple_confirmed_payments_accumulate(self):
        self._record(300000)
        self._confirm(OrderPayment.objects.get())
        self._record(200000, payment_type='INSTALLMENT')
        self._confirm(OrderPayment.objects.order_by('-pk').first())

        self.order.refresh_from_db()
        self.assertEqual(self.order.dp_amount, Decimal('500000'))
        self.assertEqual(self.order.remaining_balance, Decimal('500000'))

    def test_double_confirm_is_rejected(self):
        self._record(300000)
        payment = OrderPayment.objects.get()
        self.assertEqual(self._confirm(payment).status_code, 200)
        resp = self._confirm(payment)
        self.assertEqual(resp.status_code, 400)

    def test_void_confirmed_payment_refunds_dp(self):
        self._record(300000)
        payment = OrderPayment.objects.get()
        self._confirm(payment)

        resp = self._void(payment)
        self.assertEqual(resp.status_code, 200)
        payment.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(payment.status, OrderPayment.Status.REFUNDED)
        self.assertEqual(self.order.dp_amount, Decimal('0'))

    def test_void_pending_payment_keeps_dp(self):
        self._record(300000)
        payment = OrderPayment.objects.get()
        resp = self._void(payment)
        self.assertEqual(resp.status_code, 200)
        payment.refresh_from_db()
        self.assertEqual(payment.status, OrderPayment.Status.FAILED)
        self.order.refresh_from_db()
        self.assertEqual(self.order.dp_amount, Decimal('0'))

    def test_invalid_record_form_redirects_back(self):
        resp = self.client.post(
            reverse('payments:record_order_payment', args=[self.order.pk]),
            {'method': 'CASH'},
        )
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(OrderPayment.objects.count(), 0)

    def test_designer_cannot_record_or_list(self):
        self.client.force_login(self.designer)
        resp = self._record(100000)
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(OrderPayment.objects.count(), 0)

        payment = OrderPayment.objects.create(
            order=self.order, amount=Decimal('100000'), method='CASH',
        )
        self.assertEqual(self._confirm(payment).status_code, 403)
        self.assertEqual(self._void(payment).status_code, 403)

        resp = self.client.get(reverse('payments:order_payment_list'))
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp.url, reverse('core:dashboard'))

    def test_order_payment_list_renders_with_summary(self):
        self._record(300000)
        self._confirm(OrderPayment.objects.get())
        self._record(100000, payment_type='INSTALLMENT')

        resp = self.client.get(reverse('payments:order_payment_list'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, self.order.order_number)
        self.assertEqual(resp.context['confirmed_total'], Decimal('300000'))
        self.assertEqual(resp.context['pending_total'], Decimal('100000'))

    def test_order_payment_list_search(self):
        self._record(300000)
        resp = self.client.get(
            reverse('payments:order_payment_list') + '?q={}'.format(self.customer.full_name),
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.context['payments']), 1)

        resp = self.client.get(
            reverse('payments:order_payment_list') + '?q=TIDAK-ADA',
        )
        self.assertEqual(len(resp.context['payments']), 0)
