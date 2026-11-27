"""Test otomatis alur POS & transaksi (Fase 3) — cart, barcode, checkout, cancel, invoice."""
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from accounts.models import Role, User
from catalog.models import Category, Product, ProductVariant
from customers.models import Customer
from inventory.models import StockMovement
from payments.models import Payment
from sales.models import Transaction, TransactionItem


def _make_user(username, role_code):
    role, _ = Role.objects.get_or_create(
        code=role_code, defaults={'name': role_code.title()}
    )
    return User.objects.create_user(
        username=username, password='pass1234', role=role,
    )


def _make_variant(stock=10, price=100000, barcode='8991000000001',
                  product_status='ACTIVE', sku='VL-DRS-001'):
    category, _ = Category.objects.get_or_create(
        name='Dress', defaults={'slug': 'dress'},
    )
    product = Product.objects.create(
        sku=sku, name='Veloura Dress', category=category,
        selling_price=price, status=product_status,
    )
    variant = ProductVariant.objects.create(
        product=product, sku=sku + '-M', barcode=barcode,
        size='M', color='Black', stock_quantity=stock,
    )
    return product, variant


class PosAccessTests(TestCase):
    """Pembatasan akses role pada modul POS."""

    def setUp(self):
        self.admin = _make_user('adm_pos', 'ADMIN')
        self.cashier = _make_user('csh_pos', 'CASHIER')
        self.designer = _make_user('dsn_pos', 'DESIGNER')
        _, self.variant = _make_variant()

    def test_pos_requires_login(self):
        resp = self.client.get(reverse('sales:pos'))
        self.assertEqual(resp.status_code, 302)
        self.assertIn(reverse('accounts:login'), resp.url)

    def test_pos_renders_for_cashier(self):
        self.client.force_login(self.cashier)
        resp = self.client.get(reverse('sales:pos'))
        self.assertEqual(resp.status_code, 200)

    def test_designer_cannot_open_pos(self):
        self.client.force_login(self.designer)
        resp = self.client.get(reverse('sales:pos'))
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp.url, reverse('core:dashboard'))

    def test_designer_cart_endpoints_forbidden(self):
        self.client.force_login(self.designer)
        for url in (reverse('sales:cart_add'), reverse('sales:cart_remove'),
                    reverse('sales:cart_clear'), reverse('sales:checkout')):
            resp = self.client.post(url, {'variant_id': self.variant.pk})
            self.assertEqual(resp.status_code, 403, url)

    def test_designer_cannot_view_transactions(self):
        tx = Transaction.objects.create(cashier=self.cashier, grand_total=1000)
        self.client.force_login(self.designer)
        for url in (reverse('sales:transaction_list'),
                    reverse('sales:transaction_detail', args=[tx.pk]),
                    reverse('sales:invoice_pdf', args=[tx.pk])):
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 403, url)

    def test_transaction_list_and_detail_for_cashier(self):
        tx = Transaction.objects.create(
            cashier=self.cashier, grand_total=250000, payment_status='PAID',
        )
        self.client.force_login(self.cashier)
        resp = self.client.get(reverse('sales:transaction_list'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, tx.transaction_number)

        resp = self.client.get(reverse('sales:transaction_detail', args=[tx.pk]))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, tx.transaction_number)


class CartTests(TestCase):
    """Session cart: tambah, akumulasi, hapus, dan validasi stok."""

    def setUp(self):
        self.cashier = _make_user('csh_cart', 'CASHIER')
        self.designer = _make_user('dsn_cart', 'DESIGNER')
        _, self.variant = _make_variant(stock=10)
        self.client.force_login(self.cashier)

    def _cart(self):
        return self.client.session.get('cart', [])

    def test_cart_add_success(self):
        resp = self.client.post(
            reverse('sales:cart_add'),
            {'variant_id': self.variant.pk, 'quantity': 2},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()['ok'])
        cart = self._cart()
        self.assertEqual(len(cart), 1)
        self.assertEqual(cart[0]['quantity'], 2)
        self.assertEqual(cart[0]['unit_price'], '100000.00')

    def test_cart_add_accumulates_quantity(self):
        url = reverse('sales:cart_add')
        self.client.post(url, {'variant_id': self.variant.pk, 'quantity': 3})
        self.client.post(url, {'variant_id': self.variant.pk, 'quantity': 4})
        self.assertEqual(self._cart()[0]['quantity'], 7)

    def test_cart_add_insufficient_stock(self):
        resp = self.client.post(
            reverse('sales:cart_add'),
            {'variant_id': self.variant.pk, 'quantity': 11},
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn('Insufficient stock', resp.json()['error'])

    def test_cart_add_exceeds_stock_already_in_cart(self):
        url = reverse('sales:cart_add')
        self.client.post(url, {'variant_id': self.variant.pk, 'quantity': 8})
        resp = self.client.post(url, {'variant_id': self.variant.pk, 'quantity': 5})
        self.assertEqual(resp.status_code, 400)
        self.assertIn('already 8 in cart', resp.json()['error'])
        self.assertEqual(self._cart()[0]['quantity'], 8)

    def test_cart_add_invalid_quantity(self):
        resp = self.client.post(
            reverse('sales:cart_add'),
            {'variant_id': self.variant.pk, 'quantity': 'abc'},
        )
        self.assertEqual(resp.status_code, 400)

        resp = self.client.post(
            reverse('sales:cart_add'),
            {'variant_id': self.variant.pk, 'quantity': 0},
        )
        self.assertEqual(resp.status_code, 400)

    def test_cart_add_unknown_variant(self):
        resp = self.client.post(
            reverse('sales:cart_add'), {'variant_id': 999999, 'quantity': 1},
        )
        self.assertEqual(resp.status_code, 404)

    def test_cart_add_inactive_product(self):
        _, inactive = _make_variant(product_status='DRAFT', sku='VL-DRS-002',
                                    barcode='8991000000002')
        resp = self.client.post(
            reverse('sales:cart_add'), {'variant_id': inactive.pk, 'quantity': 1},
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn('not active', resp.json()['error'])

    def test_cart_remove_and_clear(self):
        url = reverse('sales:cart_add')
        self.client.post(url, {'variant_id': self.variant.pk, 'quantity': 1})
        resp = self.client.post(
            reverse('sales:cart_remove'), {'variant_id': self.variant.pk},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(self._cart(), [])

        self.client.post(url, {'variant_id': self.variant.pk, 'quantity': 1})
        resp = self.client.post(reverse('sales:cart_clear'))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(self._cart(), [])

    def test_barcode_lookup(self):
        resp = self.client.get(
            reverse('sales:barcode_lookup'), {'barcode': self.variant.barcode},
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data['ok'])
        self.assertEqual(data['variant_id'], self.variant.pk)
        self.assertEqual(data['selling_price'], '100000.00')

    def test_barcode_lookup_not_found(self):
        resp = self.client.get(
            reverse('sales:barcode_lookup'), {'barcode': 'tidak-ada'},
        )
        self.assertEqual(resp.status_code, 404)

    def test_barcode_lookup_requires_param(self):
        resp = self.client.get(reverse('sales:barcode_lookup'))
        self.assertEqual(resp.status_code, 400)


class CheckoutTests(TestCase):
    """Checkout: transaksi PENDING/UNPAID, pembayaran dari modal, stok tidak dipotong."""

    def setUp(self):
        self.cashier = _make_user('csh_checkout', 'CASHIER')
        self.designer = _make_user('dsn_checkout', 'DESIGNER')
        self.customer = Customer.objects.create(full_name='Budi Santoso')
        _, self.variant = _make_variant(stock=10, price=100000)
        self.client.force_login(self.cashier)

    def _add(self, quantity=1, variant=None):
        resp = self.client.post(
            reverse('sales:cart_add'),
            {'variant_id': (variant or self.variant).pk, 'quantity': quantity},
        )
        self.assertEqual(resp.status_code, 200)

    def _checkout(self, **extra):
        payload = {'notes': 'POS sale'}
        payload.update(extra)
        return self.client.post(reverse('sales:checkout'), payload)

    def test_checkout_empty_cart(self):
        resp = self._checkout()
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(Transaction.objects.count(), 0)

    def test_checkout_creates_pending_transaction(self):
        self._add(quantity=2)
        resp = self._checkout(amount='200000', method='CASH', payment_type='FULL')
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data['ok'])

        tx = Transaction.objects.get()
        self.assertEqual(tx.status, Transaction.Status.PENDING)
        self.assertEqual(tx.payment_status, Transaction.PaymentStatus.UNPAID)
        self.assertEqual(tx.grand_total, Decimal('200000'))
        self.assertEqual(tx.cashier, self.cashier)
        self.assertFalse(tx.stock_deducted)
        item = tx.items.get()
        self.assertEqual(item.quantity, 2)

        # Pembayaran dicatat dari modal POS dengan status menunggu konfirmasi.
        payment = Payment.objects.get()
        self.assertEqual(payment.status, Payment.Status.PENDING)
        self.assertEqual(payment.amount, Decimal('200000'))
        self.assertEqual(payment.method, 'CASH')

        # Stok tidak dipotong sebelum pembayaran dikonfirmasi.
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock_quantity, 10)

        # Cart dikosongkan setelah checkout.
        self.assertEqual(self.client.session.get('cart', []), [])

    def test_checkout_without_payment_option(self):
        self._add(quantity=1)
        resp = self._checkout()
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(Transaction.objects.count(), 1)
        self.assertEqual(Payment.objects.count(), 0)

    def test_checkout_attaches_customer(self):
        self._add(quantity=1)
        resp = self._checkout(customer_id=str(self.customer.pk))
        self.assertEqual(resp.status_code, 200)
        tx = Transaction.objects.get()
        self.assertEqual(tx.customer, self.customer)

    def test_checkout_percentage_discount(self):
        self._add(quantity=2)
        resp = self._checkout(discount_amount='10', discount_type='persen')
        self.assertEqual(resp.status_code, 200)
        tx = Transaction.objects.get()
        self.assertEqual(tx.subtotal, Decimal('200000'))
        self.assertEqual(tx.discount_amount, Decimal('20000.00'))
        self.assertEqual(tx.grand_total, Decimal('180000.00'))

    def test_checkout_nominal_discount_capped_at_subtotal(self):
        self._add(quantity=1)
        resp = self._checkout(discount_amount='999999', discount_type='nominal')
        self.assertEqual(resp.status_code, 200)
        tx = Transaction.objects.get()
        self.assertEqual(tx.discount_amount, Decimal('100000'))
        self.assertEqual(tx.grand_total, Decimal('0'))

    def test_designer_cannot_checkout(self):
        self._add(quantity=1)
        self.client.force_login(self.designer)
        resp = self._checkout(amount='100000')
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(Transaction.objects.count(), 0)

    def test_cancel_pending_transaction(self):
        self._add(quantity=3)
        self._checkout()
        tx = Transaction.objects.get()

        resp = self.client.post(reverse('sales:cancel_transaction', args=[tx.pk]))
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()['ok'])

        tx.refresh_from_db()
        self.assertEqual(tx.status, Transaction.Status.CANCELLED)
        self.assertEqual(tx.payment_status, Transaction.PaymentStatus.REFUNDED)
        # Stok belum pernah dipotong → tidak ada ledger RETURN.
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock_quantity, 10)
        self.assertFalse(
            StockMovement.objects.filter(
                movement_type=StockMovement.MovementType.RETURN
            ).exists()
        )

    def test_cancel_twice_is_idempotent(self):
        self._add(quantity=1)
        self._checkout()
        tx = Transaction.objects.get()
        for _ in range(2):
            resp = self.client.post(reverse('sales:cancel_transaction', args=[tx.pk]))
            self.assertEqual(resp.status_code, 200)
        tx.refresh_from_db()
        self.assertEqual(tx.status, Transaction.Status.CANCELLED)

    def test_cancel_unknown_transaction(self):
        resp = self.client.post(reverse('sales:cancel_transaction', args=[999999]))
        self.assertEqual(resp.status_code, 404)

    def test_invoice_pdf(self):
        self._add(quantity=1)
        self._checkout()
        tx = Transaction.objects.get()
        resp = self.client.get(reverse('sales:invoice_pdf', args=[tx.pk]))
        self.assertEqual(resp.status_code, 200)
        self.assertIn('application/pdf', resp['Content-Type'])
        self.assertTrue(resp.content.startswith(b'%PDF'))

    def test_transaction_items_total(self):
        self._add(quantity=3)
        self._checkout()
        item = TransactionItem.objects.get()
        self.assertEqual(item.total, Decimal('300000'))
