from datetime import timedelta
from zoneinfo import ZoneInfo

from django.db.models import Count
from django.utils import timezone

from .models import Event, TelegramUser


MOSCOW = ZoneInfo("Europe/Moscow")
PERIODS = {
    "day": timedelta(hours=24),
    "week": timedelta(days=7),
    "month": timedelta(days=30),
}
PERIOD_LABELS = {
    "day": "Последние 24 часа",
    "week": "Последние 7 дней",
    "month": "Последние 30 дней",
}


def percentage(numerator, denominator):
    return numerator / denominator * 100 if denominator else 0


def top_shows(events, event_type):
    rows = (
        events.filter(type=event_type, show__isnull=False)
        .values("show_id", "show__title")
        .annotate(count=Count("id"))
        .order_by("-count", "show__title", "show_id")[:10]
    )
    return [
        {
            "show_id": row["show_id"],
            "title": row["show__title"],
            "count": row["count"],
        }
        for row in rows
    ]


def build_report(period, now=None):
    if period not in PERIODS:
        raise ValueError("Unknown analytics period")
    now = now or timezone.now()
    if timezone.is_naive(now):
        now = timezone.make_aware(now, MOSCOW)
    else:
        now = now.astimezone(MOSCOW)
    start = now - PERIODS[period]
    date_range = {"created_at__gte": start, "created_at__lte": now}
    events = Event.objects.filter(**date_range)

    funnel = {
        event_type: events.filter(type=event_type)
        .aggregate(count=Count("user", distinct=True))["count"]
        for event_type in Event.Type.values
    }
    funnel.update(
        view_open=percentage(funnel[Event.Type.VIEW_SHOW], funnel[Event.Type.OPEN_APP]),
        click_view=percentage(
            funnel[Event.Type.CLICK_BUY], funnel[Event.Type.VIEW_SHOW]
        ),
        click_open=percentage(
            funnel[Event.Type.CLICK_BUY], funnel[Event.Type.OPEN_APP]
        ),
    )

    return {
        "period": period,
        "period_label": PERIOD_LABELS[period],
        "start": start,
        "end": now,
        "total_users": TelegramUser.objects.count(),
        "new_users": TelegramUser.objects.filter(
            first_seen__gte=start, first_seen__lte=now
        ).count(),
        "active_users": events.values("user").distinct().count(),
        "funnel": {
            "open": funnel[Event.Type.OPEN_APP],
            "view": funnel[Event.Type.VIEW_SHOW],
            "click": funnel[Event.Type.CLICK_BUY],
            "view_open": funnel["view_open"],
            "click_view": funnel["click_view"],
            "click_open": funnel["click_open"],
        },
        "top_viewed": top_shows(events, Event.Type.VIEW_SHOW),
        "top_clicked": top_shows(events, Event.Type.CLICK_BUY),
    }
