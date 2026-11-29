from django.db.models import Prefetch
from django.utils import timezone
from django.utils.cache import patch_cache_control
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Session, Show, ShowPerson

MONTH_KEYS = (
    "jan", "feb", "mar", "apr", "may", "jun",
    "jul", "aug", "sep", "oct", "nov", "dec",
)
MONTH_LABELS = (
    "янв", "фев", "мар", "апр", "май", "июн",
    "июл", "авг", "сен", "окт", "ноя", "дек",
)
WEEKDAY_LABELS = ("пн", "вт", "ср", "чт", "пт", "сб", "вс")


def serialize_price(price):
    if price is None:
        return None
    if price == price.to_integral_value():
        return int(price)
    return float(price)


def serialize_session(session):
    local_datetime = timezone.localtime(session.datetime)
    return {
        "id": session.id,
        "startsAt": local_datetime.isoformat(),
        "month": MONTH_KEYS[local_datetime.month - 1],
        "year": local_datetime.year,
        "dateLabel": (
            f"{local_datetime.day} {MONTH_LABELS[local_datetime.month - 1]}, "
            f"{WEEKDAY_LABELS[local_datetime.weekday()]}"
        ),
        "time": local_datetime.strftime("%H:%M"),
        "status": session.status,
        "price": serialize_price(session.price),
        "ticketUrl": session.ticket_url,
    }


class ShowListView(APIView):
    """GET /api/shows/ — публичная афиша для Mini App."""

    def get(self, request):
        now = timezone.now()
        visible_sessions = (
            Session.objects.exclude(status=Session.Status.CANCELED)
            .filter(datetime__gte=now)
            .order_by("datetime")
        )
        shows = (
            Show.objects.filter(is_published=True)
            .prefetch_related(
                Prefetch(
                    "sessions", queryset=visible_sessions, to_attr="visible_sessions"
                ),
                "show_persons__person",
            )
            .order_by("title")
        )

        data = []
        for show in shows:
            memberships = list(show.show_persons.all())

            def names(role):
                return ", ".join(
                    membership.person.name
                    for membership in memberships
                    if membership.role == role
                )

            data.append(
                {
                    "id": show.id,
                    "title": show.title,
                    "author": names(ShowPerson.Role.AUTHOR),
                    "director": names(ShowPerson.Role.DIRECTOR),
                    "stage": show.stage,
                    "stageLabel": show.stage_label,
                    "ageRating": show.age_rating,
                    "genre": show.genre,
                    "duration": show.duration,
                    "isPremiere": show.is_premiere,
                    "pushkinCard": show.pushkin_card,
                    "badgeText": show.badge_text,
                    "shortHook": show.short_hook,
                    "description": show.description,
                    "image": (
                        request.build_absolute_uri(show.image.url)
                        if show.image
                        else ""
                    ),
                    "actors": [
                        {
                            "name": membership.person.name,
                            "role": membership.character_name,
                            "photo": (
                                request.build_absolute_uri(membership.person.photo.url)
                                if membership.person.photo
                                else None
                            ),
                        }
                        for membership in memberships
                        if membership.role == ShowPerson.Role.ACTOR
                    ],
                    "sessions": [
                        serialize_session(session)
                        for session in show.visible_sessions
                    ],
                }
            )

        response = Response({"shows": data})
        patch_cache_control(response, max_age=60)
        return response
