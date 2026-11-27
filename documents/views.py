"""
Documents — gudang dokumen: invoice PDF, bukti pembayaran, dan lampiran order.
Semua dokumen diambil dari record yang sudah ada (tidak ada upload baru).
"""
import os

from django.contrib.auth.decorators import login_required
from django.core.files.storage import default_storage
from django.db.models import Q
from django.http import Http404, HttpResponse
from django.shortcuts import render
from django.utils import timezone

from core.views import role_required


@login_required
@role_required('ADMIN', 'CASHIER', 'DESIGNER')
def index(request):
    """Daftar semua dokumen yang tersimpan di sistem."""
    from payments.models import OrderPayment, Payment
    from sales.models import Transaction

    q = (request.GET.get('q') or '').strip()
    docs = []

    # Invoice POS (dibuat on-demand, selalu tersedia untuk transaksi)
    tx_qs = Transaction.objects.select_related('customer', 'cashier')
    if q:
        tx_qs = tx_qs.filter(
            Q(transaction_number__icontains=q)
            | Q(customer__full_name__icontains=q)
        )
    for t in tx_qs.order_by('-transaction_date')[:100]:
        docs.append({
            'name': 'Invoice {}'.format(t.transaction_number),
            'kind': 'Invoice PDF',
            'icon': 'file-text',
            'size': '—',
            'date': t.transaction_date,
            'owner': t.customer.full_name if t.customer else 'Pelanggan umum',
            'url': '/sales/{}/invoice/'.format(t.pk),
            'external': False,
        })

    # Bukti pembayaran POS
    payments = Payment.objects.filter(
        payment_proof__isnull=False
    ).exclude(payment_proof='').select_related('transaction__customer')
    if q:
        payments = payments.filter(
            Q(transaction__transaction_number__icontains=q)
            | Q(transaction__customer__full_name__icontains=q)
        )
    for p in payments.order_by('-created_at')[:100]:
        docs.append({
            'name': os.path.basename(p.payment_proof.name),
            'kind': 'Bukti Pembayaran',
            'icon': 'image',
            'size': _file_size(p.payment_proof.name),
            'date': p.created_at,
            'owner': (p.transaction.customer.full_name
                      if p.transaction.customer else p.transaction.transaction_number),
            'url': p.payment_proof.url,
            'external': True,
        })

    # Bukti pembayaran custom order
    order_payments = OrderPayment.objects.filter(
        payment_proof__isnull=False
    ).exclude(payment_proof='').select_related('order__customer')
    if q:
        order_payments = order_payments.filter(
            Q(order__order_number__icontains=q)
            | Q(order__customer__full_name__icontains=q)
        )
    for p in order_payments.order_by('-created_at')[:100]:
        docs.append({
            'name': os.path.basename(p.payment_proof.name),
            'kind': 'Bukti DP/Order',
            'icon': 'image',
            'size': _file_size(p.payment_proof.name),
            'date': p.created_at,
            'owner': (p.order.customer.full_name
                      if p.order.customer else p.order.order_number),
            'url': p.payment_proof.url,
            'external': True,
        })

    docs.sort(key=lambda d: d['date'] or timezone.now(), reverse=True)

    context = {
        'docs': docs,
        'q': q,
        'total': len(docs),
        'invoice_count': sum(1 for d in docs if d['kind'] == 'Invoice PDF'),
        'proof_count': sum(1 for d in docs if d['kind'] != 'Invoice PDF'),
    }
    return render(request, 'documents/index.html', context)


@login_required
@role_required('ADMIN', 'CASHIER', 'DESIGNER')
def serve(request, path):
    """Sajikan file media yang terkait dokumen (aman: di dalam MEDIA_ROOT)."""
    from django.conf import settings

    full = os.path.normpath(os.path.join(settings.MEDIA_ROOT, path))
    media_root = os.path.normpath(settings.MEDIA_ROOT)
    if not full.startswith(media_root + os.sep) or not os.path.isfile(full):
        raise Http404
    content_type = 'application/octet-stream'
    ext = os.path.splitext(full)[1].lower()
    if ext in ('.pdf',):
        content_type = 'application/pdf'
    elif ext in ('.png', '.jpg', '.jpeg', '.gif', '.webp'):
        content_type = 'image/' + ext.lstrip('.')
    with open(full, 'rb') as fh:
        return HttpResponse(fh.read(), content_type=content_type)


def _file_size(name):
    try:
        size = default_storage.size(name)
    except Exception:
        return '—'
    if size < 1024:
        return '{} B'.format(size)
    if size < 1024 * 1024:
        return '{:.1f} KB'.format(size / 1024)
    return '{:.1f} MB'.format(size / (1024 * 1024))
