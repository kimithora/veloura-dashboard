from django.contrib import admin

from .models import Notification


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ('title', 'recipient', 'role_code', 'is_read', 'created_at')
    list_filter = ('is_read', 'role_code')
    search_fields = ('title', 'message')
    readonly_fields = ('created_at', 'updated_at')
