"""Analytics — dashboard analitik dengan chart berbasis HTML/SVG (tanpa library eksternal)."""
from datetime import date, timedelta

from django.core.paginator import Paginator
from django.db.models import Count, F, Sum
from django.utils import timezone
from django.views.generic import TemplateView

from catalog.models import Product
from core.mixins import RoleRequiredMixin
from inventory.models import Material, StockMovement
from orders.models import Order
from payments.models import OrderPayment, Payment
from sales.models import Transaction, TransactionItem

DAYS = 30


def _daterange(days: int):
    """Daftar tanggal dari `days` hari lalu sampai hari ini (chronological)."""
    today = timezone.localdate()
    return [today - timedelta(days=i) for i in range(days - 1, -1, -1)]


class AnalyticsDashboardView(RoleRequiredMixin, TemplateView):
    """Overview analitik penjualan, produk, pembayaran, order, dan stok."""

    required_roles = ('ADMIN',)
    template_name = 'analytics/index.html'

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        today = timezone.localdate()
        month_ago = today - timedelta(days=DAYS)

        # Penjualan lunas (POS) pada 30 hari terakhir
        sales_qs = Transaction.objects.filter(
            payment_status='PAID',
            transaction_date__date__gte=month_ago,
        )
        confirmed_payments = Payment.objects.filter(
            status='CONFIRMED', confirmed_at__date__gte=month_ago,
        )
        confirmed_order_payments = OrderPayment.objects.filter(
            status='CONFIRMED', confirmed_at__date__gte=month_ago,
        )

        # ---- Ringkasan ----
        revenue = sales_qs.aggregate(v=Sum('grand_total'))['v'] or 0
        order_count = Order.objects.filter(order_date__date__gte=month_ago).count()
        top_item = (
            TransactionItem.objects.filter(transaction__in=sales_qs)
            .values('product_variant__product__name')
            .annotate(qty=Sum('quantity'))
            .order_by('-qty')
            .first()
        )

        # ---- Tren penjualan harian (30 hari) ----
        day_rows = (
            sales_qs.annotate(d=F('transaction_date__date'))
            .values('d')
            .annotate(v=Sum('grand_total'))
        )
        by_day = {str(r['d']): r['v'] for r in day_rows}
        has_sales = bool(by_day)
        days = _daterange(DAYS)
        daily = [float(by_day.get(str(d), 0)) for d in days]
        peak = max(daily) if daily else 0

        w, h, pad = 600, 220, 8
        n = len(daily)
        chart_points = []
        chart_labels = []
        for i, val in enumerate(daily):
            x = pad + (w - 2 * pad) * (i / max(n - 1, 1))
            ratio = (val / peak) if peak else 0
            y = h - pad - (h - 2 * pad) * ratio
            chart_points.append(f'{x:.1f},{y:.1f}')
            if i % 5 == 0 or i == n - 1:
                chart_labels.append({'x': x, 'label': days[i].strftime('%d/%m')})

        # ---- Top produk (via item) ----
        top_products = list(
            TransactionItem.objects.filter(transaction__in=sales_qs)
            .values('product_variant__product__name')
            .annotate(qty=Sum('quantity'), revenue=Sum('total'))
            .order_by('-qty')[:5]
        )
        max_qty = top_products[0]['qty'] if top_products else 0

        # ---- Metode pembayaran (POS + custom order) ----
        pos_methods = list(
            confirmed_payments.values('method')
            .annotate(total=Sum('amount'), count=Count('id'))
            .order_by('-total')
        )
        order_methods = list(
            confirmed_order_payments.values('method')
            .annotate(total=Sum('amount'), count=Count('id'))
            .order_by('-total')
        )
        method_map = {}
        method_labels = dict(Payment.Method.choices)
        for src in (pos_methods, order_methods):
            for m in src:
                entry = method_map.setdefault(
                    m['method'],
                    {'method': m['method'], 'label': method_labels.get(m['method'], m['method']),
                     'total': 0, 'count': 0},
                )
                entry['total'] += float(m['total'] or 0)
                entry['count'] += m['count']
        methods = sorted(method_map.values(), key=lambda x: -x['total'])
        method_total = sum(m['total'] for m in methods)

        # ---- Status order ----
        order_statuses = list(
            Order.objects.filter(order_date__date__gte=month_ago)
            .values('status')
            .annotate(count=Count('id'))
            .order_by('status')
        )
        status_total = sum(s['count'] for s in order_statuses)

        # ---- Stok kritis ----
        critical_materials = list(
            Material.objects.filter(stock_quantity__lte=F('min_stock'))
            .order_by('stock_quantity')[:5]
        )
        low_stock_products = list(
            Product.objects.filter(status='ACTIVE')
            .annotate(stock=Sum('variants__stock_quantity',
                                filter=_active_variant_q()))
            .filter(stock__lte=F('min_stock'))
            .order_by('stock')[:5]
        )

        recent_movements = list(
            StockMovement.objects
            .select_related('user')
            .order_by('-created_at')[:8]
        )

        ctx.update({
            'days_label': DAYS,
            'revenue': revenue,
            'order_count': order_count,
            'top_product': top_item,
            'has_sales': has_sales,
            'chart_svg': _line_chart_svg(chart_points, chart_labels, w, h, DAYS) if has_sales else '',
            'daily': list(zip(days, daily)),
            'peak': peak,
            'top_products': top_products,
            'max_qty': max_qty,
            'methods': methods,
            'method_total': method_total,
            'order_statuses': order_statuses,
            'status_total': status_total,
            'critical_materials': critical_materials,
            'low_stock_products': low_stock_products,
            'recent_movements': recent_movements,
            'today': today,
            'month_ago': month_ago,
        })
        return ctx


def _active_variant_q():
    from django.db.models import Q
    return Q(variants__is_active=True)


def _line_chart_svg(points, labels, w, h, days):
    """SVG line chart sederhana (area + garis)."""
    if not points:
        return ''
    area = (
        f'M {points[0]} L ' + ' L '.join(points)
        + f' L {points[-1].split(",")[0]},{h} L {points[0].split(",")[0]},{h} Z'
    )
    line = 'M ' + ' L '.join(points)
    label_svg = ''.join(
        f'<text x="{l["x"]:.1f}" y="{h - 4}" text-anchor="middle" font-size="10" '
        f'fill="var(--muted, #8a8a8a)">{l["label"]}</text>'
        for l in labels
    )
    last_x, last_y = points[-1].split(',')
    return (
        f'<svg viewBox="0 0 {w} {h}" class="analytics-svg" '
        f'preserveAspectRatio="none" role="img" aria-label="Tren penjualan {days} hari">'
        f'<path d="{area}" fill="var(--veloura-gold, #b9975c)" fill-opacity="0.14"></path>'
        f'<path d="{line}" fill="none" stroke="var(--veloura-gold, #b9975c)" stroke-width="2.5" '
        f'stroke-linejoin="round" stroke-linecap="round"></path>'
        f'<circle cx="{last_x}" cy="{last_y}" r="4" fill="var(--veloura-gold, #b9975c)"></circle>'
        f'{label_svg}</svg>'
    )


class SalesReportView(RoleRequiredMixin, TemplateView):
    """Laporan penjualan + ekspor CSV per rentang tanggal."""

    required_roles = ('ADMIN', 'CASHIER')
    template_name = 'analytics/report.html'

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        today = timezone.localdate()
        default_from = today - timedelta(days=30)

        raw_from = self.request.GET.get('start', '')
        raw_to = self.request.GET.get('end', '')
        try:
            start = date.fromisoformat(raw_from) if raw_from else default_from
        except ValueError:
            start = default_from
        try:
            end = date.fromisoformat(raw_to) if raw_to else today
        except ValueError:
            end = today
        if start > end:
            start, end = end, start

        transactions = (
            Transaction.objects.filter(
                payment_status='PAID',
                transaction_date__date__gte=start,
                transaction_date__date__lte=end,
            )
            .select_related('cashier', 'customer')
            .prefetch_related('items__product_variant__product')
            .order_by('-transaction_date')
        )

        page = Paginator(transactions, 25).get_page(self.request.GET.get('page'))
        totals = transactions.aggregate(
            revenue=Sum('grand_total'),
            count=Count('id'),
        )
        qty_agg = TransactionItem.objects.filter(
            transaction__in=transactions,
        ).aggregate(qty=Sum('quantity'))

        by_day = list(
            transactions.annotate(d=F('transaction_date__date'))
            .values('d')
            .annotate(revenue=Sum('grand_total'), count=Count('id'))
            .order_by('d')
        )
        item_qty_by_day = {
            str(r['d']): r['qty']
            for r in TransactionItem.objects.filter(transaction__in=transactions)
            .annotate(d=F('transaction__transaction_date__date'))
            .values('d')
            .annotate(qty=Sum('quantity'))
        }
        for row in by_day:
            row['qty'] = item_qty_by_day.get(str(row['d']), 0)
        peak = max((float(r['revenue'] or 0) for r in by_day), default=0)

        ctx.update({
            'start': start,
            'end': end,
            'transactions': page,
            'totals': totals,
            'total_qty': qty_agg['qty'] or 0,
            'by_day': by_day,
            'peak': peak,
            'range_days': (end - start).days + 1,
            'querystring': f'start={start.isoformat()}&end={end.isoformat()}',
        })
        return ctx

    def render_to_response(self, context, **response_kwargs):
        if self.request.GET.get('format') == 'csv':
            return self._csv(context)
        return super().render_to_response(context, **response_kwargs)

    def _csv(self, context):
        import csv
        from django.http import HttpResponse

        response = HttpResponse(content_type='text/csv; charset=utf-8')
        response['Content-Disposition'] = (
            f'attachment; filename="laporan_penjualan_'
            f'{context["start"]}_{context["end"]}.csv"'
        )
        writer = csv.writer(response)
        writer.writerow(['Tanggal', 'No. Transaksi', 'Kasir', 'Pelanggan',
                         'Item', 'Jumlah', 'Total'])
        for t in context['transactions']:
            item_desc = '; '.join(
                f'{i.product_variant.product.name} x{i.quantity}' for i in t.items.all()
            )
            writer.writerow([
                t.transaction_date.strftime('%Y-%m-%d %H:%M'),
                t.transaction_number,
                t.cashier.get_full_name() if t.cashier else '',
                t.customer.get_full_name() if t.customer else 'Umum',
                item_desc,
                sum(i.quantity for i in t.items.all()),
                t.grand_total,
            ])
        return response
