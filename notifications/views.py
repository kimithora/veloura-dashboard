from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect
from django.views.generic import ListView

from core.mixins import RoleRequiredMixin

from .models import Notification


class NotificationListView(LoginRequiredMixin, ListView):
    """Daftar notifikasi milik user saat ini (atau role-nya)."""

    model = Notification
    template_name = 'notifications/list.html'
    context_object_name = 'notifications'
    paginate_by = 20

    def get_queryset(self):
        user = self.request.user
        return (
            Notification.objects
            .filter(Q(recipient=user) | Q(role_code=user.role.code if user.role else ''))
            .distinct()
        )

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        qs = self.get_queryset()
        ctx['unread_count'] = qs.filter(is_read=False).count()
        return ctx


class MarkAllReadView(RoleRequiredMixin, ListView):
    """Tandai semua notifikasi sebagai sudah dibaca (POST)."""

    required_roles = ('ADMIN', 'CASHIER', 'DESIGNER')
    model = Notification
    template_name = 'notifications/list.html'

    def post(self, request, *args, **kwargs):
        user = request.user
        Notification.objects.filter(
            Q(recipient=user) | Q(role_code=user.role.code if user.role else ''),
            is_read=False,
        ).update(is_read=True)
        return redirect('notifications:index')


def mark_read(request, pk):
    """Tandai satu notifikasi sudah dibaca lalu pindah ke URL tujuannya."""
    user = request.user
    if not user.is_authenticated:
        return redirect('accounts:login')
    notif = get_object_or_404(
        Notification, pk=pk,
    )
    allowed = (
        notif.recipient_id == user.pk
        or (notif.role_code and user.role and notif.role_code == user.role.code)
    )
    if not allowed:
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied
    notif.mark_read()
    return redirect(notif.url or 'notifications:index')
