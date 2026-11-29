from django.contrib import admin

from .models import Event, TelegramUser


class ReadOnlyModelAdmin(admin.ModelAdmin):
    def has_view_permission(self, request, obj=None):
        return request.user.is_active and request.user.is_staff

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(TelegramUser)
class TelegramUserAdmin(ReadOnlyModelAdmin):
    list_display = (
        "telegram_id",
        "username",
        "first_name",
        "first_seen",
        "last_seen",
    )
    search_fields = ("telegram_id", "username", "first_name")
    readonly_fields = (
        "telegram_id",
        "username",
        "first_name",
        "first_seen",
        "last_seen",
    )


@admin.register(Event)
class EventAdmin(ReadOnlyModelAdmin):
    list_display = (
        "created_at",
        "type",
        "user",
        "show",
        "session_id",
        "campaign",
    )
    list_filter = ("type", "created_at")
    search_fields = (
        "user__telegram_id",
        "user__username",
        "show__title",
        "session_id",
        "campaign",
    )
    readonly_fields = (
        "user",
        "type",
        "show",
        "session_id",
        "campaign",
        "created_at",
    )
