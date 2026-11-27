from django.conf import settings
from django.db import models

from core.models import BaseModel


class Notification(BaseModel):
    """
    In-app notification untuk user tertentu (atau semua user satu role).
    Dipakai bell icon di topbar.
    """

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name='notifications', null=True, blank=True,
        help_text='Kosongkan jika ditujukan ke seluruh role.',
    )
    role_code = models.CharField(
        max_length=20, blank=True,
        help_text='Jika terisi, notifikasi ini untuk semua user dengan role ini.',
    )
    title = models.CharField(max_length=200)
    message = models.TextField()
    url = models.CharField(max_length=300, blank=True)
    is_read = models.BooleanField(default=False)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Notification'
        verbose_name_plural = 'Notifications'
        indexes = [
            models.Index(fields=['recipient', '-created_at']),
            models.Index(fields=['role_code', '-created_at', 'is_read']),
        ]

    def __str__(self):
        return '{} → {}'.format(self.title, self.recipient or self.role_code)

    @property
    def icon(self):
        lower = (self.title + ' ' + self.message).lower()
        if 'pembayaran' in lower or 'payment' in lower:
            return 'credit-card'
        if 'order' in lower:
            return 'shopping-bag'
        if 'stok' in lower or 'material' in lower:
            return 'package'
        if 'qc' in lower or 'quality' in lower:
            return 'clipboard-check'
        return 'bell'

    def mark_read(self):
        if not self.is_read:
            self.is_read = True
            self.save(update_fields=['is_read', 'updated_at'])


def notify(recipient=None, role_code='', title='', message='', url=''):
    """Buat notifikasi. Aman dipanggil dari mana pun (gagal = silent)."""
    if not recipient and not role_code:
        return None
    try:
        return Notification.objects.create(
            recipient=recipient, role_code=role_code,
            title=title, message=message, url=url,
        )
    except Exception:  # pragma: no cover - jangan pernah gagalkan bisnis utama
        return None


def notify_admins(title, message, url=''):
    """Notifikasi untuk semua user berrole ADMIN."""
    return notify(role_code='ADMIN', title=title, message=message, url=url)


def notify_role(role_code, title, message, url=''):
    return notify(role_code=role_code, title=title, message=message, url=url)
