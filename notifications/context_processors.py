"""
Context processor: jumlah notifikasi belum dibaca untuk bell icon di topbar.
"""
from django.db.models import Q


def notification_count(request):
    ctx = {'unread_notifications': 0}
    user = getattr(request, 'user', None)
    if user is None or not user.is_authenticated:
        return ctx
    try:
        role_code = user.role.code if user.role else ''
        from notifications.models import Notification
        ctx['unread_notifications'] = (
            Notification.objects
            .filter(is_read=False)
            .filter(Q(recipient=user) | Q(role_code=role_code))
            .distinct()
            .count()
        )
    except Exception:
        ctx['unread_notifications'] = 0
    return ctx
