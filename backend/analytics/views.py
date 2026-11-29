import hashlib
import hmac
import json
from urllib.parse import parse_qsl

from django.conf import settings
from django.contrib.admin.views.decorators import staff_member_required
from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from content.models import Session, Show

from .models import Event, TelegramUser
from .services import PERIODS, build_report


def error_response(message, status):
    return JsonResponse({"ok": False, "error": message}, status=status)


def verified_init_data(init_data, bot_token):
    if not isinstance(init_data, str) or not init_data:
        return None
    pairs = parse_qsl(init_data, keep_blank_values=True)
    received_hash = next((value for key, value in pairs if key == "hash"), None)
    if not received_hash:
        return None
    data_check_string = "\n".join(
        f"{key}={value}" for key, value in sorted(
            (key, value) for key, value in pairs if key != "hash"
        )
    )
    secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    expected_hash = hmac.new(
        secret, data_check_string.encode(), hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(received_hash, expected_hash):
        return None
    return dict(pairs)


def valid_optional_string(value, max_length):
    return value is None or (
        isinstance(value, str) and len(value) <= max_length
    )


@csrf_exempt
@require_POST
def create_event(request):
    bot_token = getattr(settings, "BOT_TOKEN", "")
    if not bot_token:
        return error_response("Telegram bot token is not configured", 503)
    try:
        payload = json.loads(request.body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return error_response("Invalid JSON payload", 400)
    if not isinstance(payload, dict):
        return error_response("JSON payload must be an object", 400)

    init_data = verified_init_data(payload.get("initData"), bot_token)
    if init_data is None:
        return error_response("Invalid Telegram signature", 403)
    try:
        user_data = json.loads(init_data.get("user", ""))
    except json.JSONDecodeError:
        return error_response("Invalid Telegram user", 400)
    if not isinstance(user_data, dict):
        return error_response("Invalid Telegram user", 400)

    telegram_id = user_data.get("id")
    username = user_data.get("username")
    first_name = user_data.get("first_name", "")
    if (
        not isinstance(telegram_id, int)
        or isinstance(telegram_id, bool)
        or not valid_optional_string(username, 255)
        or not isinstance(first_name, str)
        or len(first_name) > 255
    ):
        return error_response("Invalid Telegram user", 400)

    event_type = payload.get("type")
    show_id = payload.get("show_id")
    session_id = payload.get("session_id")
    campaign = payload.get("campaign")
    if event_type not in Event.Type.values:
        return error_response("Invalid event type", 400)
    if not valid_optional_string(session_id, 150) or not valid_optional_string(
        campaign, 255
    ):
        return error_response("Invalid event fields", 400)

    show = None
    if event_type == Event.Type.OPEN_APP:
        if show_id is not None:
            return error_response("open_app must not include show_id", 400)
    elif event_type == Event.Type.VIEW_SHOW:
        show = Show.objects.filter(pk=show_id).first() if show_id else None
        if show is None:
            return error_response("view_show requires an existing show", 400)
    else:
        session = (
            Session.objects.filter(pk=session_id, show_id=show_id)
            .select_related("show")
            .first()
            if show_id and session_id
            else None
        )
        if session is None:
            return error_response(
                "click_buy requires a session matching show_id", 400
            )
        show = session.show

    now = timezone.now()
    user_values = {
        "username": username,
        "first_name": first_name,
        "last_seen": now,
    }
    user, _ = TelegramUser.objects.update_or_create(
        telegram_id=telegram_id,
        defaults=user_values,
        create_defaults={**user_values, "first_seen": now},
    )
    Event.objects.create(
        user=user,
        type=event_type,
        show=show,
        session_id=session_id,
        campaign=campaign,
        created_at=now,
    )
    return JsonResponse({"ok": True}, status=201)


@staff_member_required
def report(request):
    period = request.GET.get("period", "day")
    if period not in PERIODS:
        period = "day"
    return render(
        request,
        "analytics/report.html",
        {"report": build_report(period)},
    )
