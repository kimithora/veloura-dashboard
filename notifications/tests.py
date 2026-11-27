"""Smoke tests untuk modul notifications (Phase 6)."""
from django.test import TestCase
from django.urls import reverse

from accounts.models import Role, User

from .models import Notification, notify, notify_admins


def _make_user(username, role_code):
    role, _ = Role.objects.get_or_create(
        code=role_code, defaults={'name': role_code.title()}
    )
    return User.objects.create_user(
        username=username, password='pass1234', role=role,
    )


class NotificationModelTests(TestCase):
    def test_notify_role(self):
        notify(role_code='ADMIN', title='Halo', message='Pesan', url='/')
        self.assertEqual(Notification.objects.count(), 1)

    def test_notify_without_target_is_noop(self):
        self.assertIsNone(notify(title='x', message='y'))
        self.assertEqual(Notification.objects.count(), 0)

    def test_notify_admins(self):
        notify_admins('Judul', 'Isi')
        n = Notification.objects.get()
        self.assertEqual(n.role_code, 'ADMIN')

    def test_mark_read(self):
        n = notify(role_code='ADMIN', title='a', message='b')
        n.mark_read()
        n.refresh_from_db()
        self.assertTrue(n.is_read)


class NotificationViewTests(TestCase):
    def setUp(self):
        self.admin = _make_user('adm2', 'ADMIN')
        self.designer = _make_user('dsn2', 'DESIGNER')

    def test_list_requires_login(self):
        resp = self.client.get(reverse('notifications:index'))
        self.assertEqual(resp.status_code, 302)

    def test_list_renders_for_admin(self):
        notify_admins('Pembayaran masuk', 'Rp 100.000')
        self.client.force_login(self.admin)
        resp = self.client.get(reverse('notifications:index'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Pembayaran masuk')

    def test_context_processor_unread_count(self):
        notify_admins('Satu', 'Dua')
        self.client.force_login(self.admin)
        resp = self.client.get(reverse('core:admin_dashboard'))
        self.assertEqual(resp.context['unread_notifications'], 1)

    def test_mark_all_read(self):
        notify_admins('Satu', 'Dua')
        self.client.force_login(self.admin)
        resp = self.client.post(reverse('notifications:read_all'), follow=True)
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(Notification.objects.filter(is_read=False).exists())

    def test_mark_one_read_and_permission(self):
        notify_admins('Satu', 'Dua')
        n = Notification.objects.get()
        # Designer tidak boleh menandai notifikasi admin.
        self.client.force_login(self.designer)
        resp = self.client.get(reverse('notifications:read', args=[n.pk]))
        self.assertEqual(resp.status_code, 403)

        self.client.force_login(self.admin)
        resp = self.client.get(
            reverse('notifications:read', args=[n.pk]), follow=True,
        )
        self.assertEqual(resp.status_code, 200)
        n.refresh_from_db()
        self.assertTrue(n.is_read)

    def test_role_isolation(self):
        notify(role_code='ADMIN', title='Rahasia admin', message='x')
        notify(recipient=self.designer, title='Untuk designer', message='y')
        self.client.force_login(self.designer)
        resp = self.client.get(reverse('notifications:index'))
        self.assertContains(resp, 'Untuk designer')
        self.assertNotContains(resp, 'Rahasia admin')
