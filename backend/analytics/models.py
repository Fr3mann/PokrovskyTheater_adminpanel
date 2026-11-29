from django.db import models
from django.utils import timezone

from content.models import Show


class TelegramUser(models.Model):
    telegram_id = models.BigIntegerField("Telegram ID", primary_key=True)
    username = models.CharField(
        "Имя пользователя", max_length=255, null=True, blank=True
    )
    first_name = models.CharField("Имя", max_length=255, blank=True, default="")
    first_seen = models.DateTimeField("Первый визит", default=timezone.now)
    last_seen = models.DateTimeField("Последний визит", default=timezone.now)

    class Meta:
        db_table = "tg_users"
        verbose_name = "Пользователь Telegram"
        verbose_name_plural = "Пользователи Telegram"
        ordering = ("-last_seen",)

    def __str__(self):
        return self.username or self.first_name or str(self.telegram_id)


class Event(models.Model):
    class Type(models.TextChoices):
        OPEN_APP = "open_app", "Открытие приложения"
        VIEW_SHOW = "view_show", "Просмотр спектакля"
        CLICK_BUY = "click_buy", "Переход к покупке"

    user = models.ForeignKey(
        TelegramUser,
        on_delete=models.CASCADE,
        related_name="events",
        verbose_name="Пользователь",
    )
    type = models.CharField("Тип", max_length=16, choices=Type.choices)
    show = models.ForeignKey(
        Show,
        on_delete=models.CASCADE,
        related_name="analytics_events",
        verbose_name="Спектакль",
        null=True,
        blank=True,
    )
    session_id = models.CharField(
        "ID сеанса", max_length=150, null=True, blank=True
    )
    campaign = models.CharField(
        "Кампания", max_length=255, null=True, blank=True
    )
    created_at = models.DateTimeField("Создано", default=timezone.now)

    class Meta:
        db_table = "events"
        verbose_name = "Событие"
        verbose_name_plural = "События"
        ordering = ("-created_at",)
        indexes = [
            models.Index(fields=("created_at",)),
            models.Index(fields=("type", "created_at")),
            models.Index(fields=("user", "type", "created_at")),
            models.Index(fields=("show", "type", "created_at")),
        ]

    def __str__(self):
        return f"{self.get_type_display()} — {self.user} — {self.created_at:%d.%m.%Y %H:%M}"
