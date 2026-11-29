import hashlib
import hmac
import json
from datetime import datetime, timedelta
from urllib.parse import parse_qsl, urlencode
from zoneinfo import ZoneInfo

from django.apps import apps
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.test import Client, RequestFactory, TestCase, override_settings

from content.models import Session, Show


TEST_BOT_TOKEN = "test-only-bot-token"
MOSCOW = ZoneInfo("Europe/Moscow")
NOW = datetime(2026, 11, 29, 12, 0, tzinfo=MOSCOW)


def signed_init_data(user=None, token=TEST_BOT_TOKEN, include_hash=True):
    if user is None:
        user = {"id": 1001, "username": "viewer", "first_name": "Иван"}
    values = {
        "auth_date": "1795944000",
        "query_id": "AAEtest",
        "user": json.dumps(user, ensure_ascii=False, separators=(",", ":")),
    }
    data_check_string = "\n".join(
        f"{key}={values[key]}" for key in sorted(values)
    )
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    signature = hmac.new(
        secret, data_check_string.encode(), hashlib.sha256
    ).hexdigest()
    if include_hash:
        values["hash"] = signature
    return urlencode(values)


def make_show(show_id="hamlet", title="Гамлет"):
    return Show.objects.create(
        id=show_id,
        title=title,
        author="Автор",
        director="Режиссёр",
        stage=Show.Stage.MAIN,
        stage_label="Основная сцена",
        age_group=Show.AgeGroup.ADULT,
        age_rating="16+",
        duration="2 часа",
        short_hook="Анонс",
        description="Описание",
    )


def make_session(show, session_id="hamlet-1912"):
    return Session.objects.create(
        id=session_id,
        show=show,
        datetime=NOW,
        ticket_url="https://bilet.mos.ru/event/123",
    )


def telegram_user_model():
    return apps.get_model("analytics.TelegramUser")


def event_model():
    return apps.get_model("analytics.Event")


@override_settings(BOT_TOKEN=TEST_BOT_TOKEN)
class EventApiTests(TestCase):
    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)

    def post_event(self, **overrides):
        payload = {"initData": signed_init_data(), "type": "open_app"}
        payload.update(overrides)
        return self.client.post(
            "/api/events/", data=json.dumps(payload), content_type="text/plain"
        )

    def test_valid_open_app_creates_user_and_event_from_text_plain_json(self):
        response = self.post_event(campaign="spring")

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json(), {"ok": True})
        user = telegram_user_model().objects.get(telegram_id=1001)
        self.assertEqual(user.username, "viewer")
        self.assertEqual(user.first_name, "Иван")
        self.assertIsNotNone(user.first_seen)
        self.assertEqual(user.last_seen, user.first_seen)
        event = event_model().objects.get()
        self.assertEqual(event.user, user)
        self.assertEqual(event.type, "open_app")
        self.assertIsNone(event.show)
        self.assertIsNone(event.session_id)
        self.assertEqual(event.campaign, "spring")

    def test_repeat_event_preserves_first_seen_and_updates_last_seen(self):
        self.post_event()
        user = telegram_user_model().objects.get()
        original_first_seen = user.first_seen
        previous_last_seen = original_first_seen - timedelta(seconds=1)
        user.last_seen = previous_last_seen
        user.save(update_fields=["last_seen"])

        response = self.post_event()

        self.assertEqual(response.status_code, 201)
        user.refresh_from_db()
        self.assertEqual(user.first_seen, original_first_seen)
        self.assertGreater(user.last_seen, previous_last_seen)
        self.assertEqual(event_model().objects.count(), 2)

    def test_view_show_saves_show_and_optional_ids(self):
        show = make_show()

        response = self.post_event(
            type="view_show",
            show_id=show.id,
            session_id="external-session",
            campaign="afisha",
        )

        self.assertEqual(response.status_code, 201)
        event = event_model().objects.get()
        self.assertEqual(event.type, "view_show")
        self.assertEqual(event.show, show)
        self.assertEqual(event.session_id, "external-session")
        self.assertEqual(event.campaign, "afisha")

    def test_click_buy_saves_matching_session_show_and_campaign(self):
        show = make_show()
        session = make_session(show)

        response = self.post_event(
            type="click_buy",
            show_id=show.id,
            session_id=session.id,
            campaign="email",
        )

        self.assertEqual(response.status_code, 201)
        event = event_model().objects.get()
        self.assertEqual(event.type, "click_buy")
        self.assertEqual(event.show, show)
        self.assertEqual(event.session_id, session.id)
        self.assertEqual(event.campaign, "email")

    def test_forged_init_data_is_forbidden_and_writes_nothing(self):
        forged = signed_init_data().replace("1001", "999999")

        response = self.post_event(initData=forged)

        self.assertEqual(response.status_code, 403)
        self.assertEqual(telegram_user_model().objects.count(), 0)
        self.assertEqual(event_model().objects.count(), 0)

    def test_missing_signature_is_forbidden_and_writes_nothing(self):
        response = self.post_event(initData=signed_init_data(include_hash=False))

        self.assertEqual(response.status_code, 403)
        self.assertEqual(telegram_user_model().objects.count(), 0)
        self.assertEqual(event_model().objects.count(), 0)

    @override_settings(BOT_TOKEN="")
    def test_unconfigured_token_returns_service_unavailable(self):
        response = self.post_event()

        self.assertEqual(response.status_code, 503)
        self.assertEqual(telegram_user_model().objects.count(), 0)
        self.assertEqual(event_model().objects.count(), 0)

    def test_invalid_type_is_bad_request_and_writes_nothing(self):
        response = self.post_event(type="purchase")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(telegram_user_model().objects.count(), 0)
        self.assertEqual(event_model().objects.count(), 0)

    def test_view_show_requires_existing_show(self):
        response = self.post_event(type="view_show", show_id="missing")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(event_model().objects.count(), 0)

    def test_open_app_rejects_show(self):
        show = make_show()

        response = self.post_event(show_id=show.id)

        self.assertEqual(response.status_code, 400)
        self.assertEqual(event_model().objects.count(), 0)

    def test_click_buy_requires_session_id(self):
        show = make_show()

        response = self.post_event(type="click_buy", show_id=show.id)

        self.assertEqual(response.status_code, 400)
        self.assertEqual(event_model().objects.count(), 0)

    def test_click_buy_rejects_session_from_another_show(self):
        show = make_show()
        other_show = make_show("other", "Другой спектакль")
        other_session = make_session(other_show, "other-1912")

        response = self.post_event(
            type="click_buy", show_id=show.id, session_id=other_session.id
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(event_model().objects.count(), 0)

    def test_malformed_json_is_bad_request(self):
        response = self.client.post(
            "/api/events/", data="{broken", content_type="text/plain"
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(event_model().objects.count(), 0)

    def test_user_fields_come_only_from_signed_user_json(self):
        init_data = signed_init_data(
            {"id": 2002, "first_name": "Подписанное имя"}
        )

        response = self.post_event(initData=init_data)

        self.assertEqual(response.status_code, 201)
        user = telegram_user_model().objects.get(telegram_id=2002)
        self.assertIsNone(user.username)
        self.assertEqual(user.first_name, "Подписанное имя")


class AnalyticsReportTests(TestCase):
    def setUp(self):
        TelegramUser = telegram_user_model()
        Event = event_model()
        self.show_a = make_show("show-a", "Спектакль А")
        self.show_b = make_show("show-b", "Спектакль Б")
        self.users = {}
        for key, first_seen in {
            "old": NOW - timedelta(days=40),
            "week": NOW - timedelta(days=3),
            "day": NOW - timedelta(hours=2),
            "month": NOW - timedelta(days=20),
            "inactive": NOW - timedelta(hours=1),
        }.items():
            self.users[key] = TelegramUser.objects.create(
                telegram_id=1000 + len(self.users),
                first_name=key,
                first_seen=first_seen,
                last_seen=first_seen,
            )

        def event(user_key, event_type, age, show=None):
            Event.objects.create(
                user=self.users[user_key],
                type=event_type,
                show=show,
                created_at=NOW - age,
            )

        event("old", "open_app", timedelta(hours=25))
        event("old", "view_show", timedelta(hours=25), self.show_a)
        event("old", "click_buy", timedelta(hours=25), self.show_a)
        event("week", "open_app", timedelta(days=3))
        event("week", "view_show", timedelta(days=2), self.show_a)
        event("day", "open_app", timedelta(hours=3))
        event("day", "open_app", timedelta(hours=2))
        event("day", "view_show", timedelta(hours=2), self.show_a)
        event("day", "view_show", timedelta(hours=2), self.show_a)
        event("day", "click_buy", timedelta(hours=1), self.show_a)
        event("month", "open_app", timedelta(days=20))
        event("month", "view_show", timedelta(days=19), self.show_b)
        event("month", "click_buy", timedelta(days=18), self.show_b)

    def build_report(self, period):
        from analytics.services import build_report

        return build_report(period, now=NOW)

    def test_day_report_matches_manual_rolling_24_hour_counts(self):
        report = self.build_report("day")

        self.assertEqual(report["total_users"], 5)
        self.assertEqual(report["new_users"], 2)
        self.assertEqual(report["active_users"], 1)
        self.assertEqual(report["funnel"]["open"], 1)
        self.assertEqual(report["funnel"]["view"], 1)
        self.assertEqual(report["funnel"]["click"], 1)
        self.assertEqual(report["funnel"]["view_open"], 100)
        self.assertEqual(report["funnel"]["click_view"], 100)
        self.assertEqual(report["funnel"]["click_open"], 100)
        self.assertEqual(
            report["top_viewed"],
            [{"show_id": "show-a", "title": "Спектакль А", "count": 2}],
        )
        self.assertEqual(
            report["top_clicked"],
            [{"show_id": "show-a", "title": "Спектакль А", "count": 1}],
        )

    def test_week_report_matches_manual_rolling_7_day_counts(self):
        report = self.build_report("week")

        self.assertEqual(report["total_users"], 5)
        self.assertEqual(report["new_users"], 3)
        self.assertEqual(report["active_users"], 3)
        self.assertEqual(report["funnel"]["open"], 3)
        self.assertEqual(report["funnel"]["view"], 3)
        self.assertEqual(report["funnel"]["click"], 2)
        self.assertEqual(report["funnel"]["view_open"], 100)
        self.assertAlmostEqual(report["funnel"]["click_view"], 200 / 3)
        self.assertAlmostEqual(report["funnel"]["click_open"], 200 / 3)
        self.assertEqual(report["top_viewed"][0]["count"], 4)
        self.assertEqual(report["top_clicked"][0]["count"], 2)

    def test_month_report_matches_manual_rolling_30_day_counts(self):
        report = self.build_report("month")

        self.assertEqual(report["total_users"], 5)
        self.assertEqual(report["new_users"], 4)
        self.assertEqual(report["active_users"], 4)
        self.assertEqual(report["funnel"]["open"], 4)
        self.assertEqual(report["funnel"]["view"], 4)
        self.assertEqual(report["funnel"]["click"], 3)
        self.assertEqual(report["funnel"]["view_open"], 100)
        self.assertEqual(report["funnel"]["click_view"], 75)
        self.assertEqual(report["funnel"]["click_open"], 75)
        self.assertEqual(
            [(row["show_id"], row["count"]) for row in report["top_viewed"]],
            [("show-a", 4), ("show-b", 1)],
        )
        self.assertEqual(
            [(row["show_id"], row["count"]) for row in report["top_clicked"]],
            [("show-a", 2), ("show-b", 1)],
        )

    def test_zero_funnel_denominators_return_zero_conversion(self):
        event_model().objects.all().delete()

        report = self.build_report("day")

        self.assertEqual(report["funnel"]["view_open"], 0)
        self.assertEqual(report["funnel"]["click_view"], 0)
        self.assertEqual(report["funnel"]["click_open"], 0)

    def test_top_lists_are_limited_to_ten(self):
        Event = event_model()
        for number in range(11):
            show = make_show(f"extra-{number}", f"Дополнительный {number}")
            Event.objects.create(
                user=self.users["day"],
                type="view_show",
                show=show,
                created_at=NOW,
            )
            Event.objects.create(
                user=self.users["day"],
                type="click_buy",
                show=show,
                created_at=NOW,
            )

        report = self.build_report("day")

        self.assertEqual(len(report["top_viewed"]), 10)
        self.assertEqual(len(report["top_clicked"]), 10)


class AnalyticsAccessAndAdminTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.staff = User.objects.create_superuser(
            username="admin", email="admin@example.com", password="password"
        )
        self.regular_user = User.objects.create_user(
            username="regular", password="password"
        )

    def test_analytics_requires_staff(self):
        anonymous_response = self.client.get("/analytics/")
        self.client.force_login(self.regular_user)
        regular_response = self.client.get("/analytics/")

        self.assertEqual(anonymous_response.status_code, 302)
        self.assertIn("/admin/login/", anonymous_response.url)
        self.assertEqual(regular_response.status_code, 302)
        self.assertIn("/admin/login/", regular_response.url)

    def test_staff_report_supports_all_periods_and_accessible_markup(self):
        self.client.force_login(self.staff)

        for period in ("day", "week", "month"):
            with self.subTest(period=period):
                response = self.client.get("/analytics/", {"period": period})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.context["report"]["period"], period)
                self.assertContains(response, '<form method="get"')
                self.assertContains(response, '<label for="period"')
                self.assertContains(response, "<caption>", html=False)
                self.assertContains(response, "<thead>", html=False)
                self.assertContains(response, 'tabindex="0" role="region"')

        response = self.client.get("/analytics/")
        self.assertEqual(response.context["report"]["period"], "day")

    def test_admin_contains_analytics_link(self):
        self.client.force_login(self.staff)

        response = self.client.get("/admin/")

        self.assertContains(response, 'href="/analytics/"')
        self.assertContains(response, "Аналитика")

    def test_analytics_models_are_registered_read_only(self):
        request = RequestFactory().get("/admin/")
        request.user = self.staff

        for model in (telegram_user_model(), event_model()):
            with self.subTest(model=model.__name__):
                model_admin = admin.site._registry[model]
                self.assertTrue(model_admin.has_view_permission(request))
                self.assertFalse(model_admin.has_add_permission(request))
                self.assertFalse(model_admin.has_change_permission(request))
                self.assertFalse(model_admin.has_delete_permission(request))

    def test_model_table_names_match_contract(self):
        self.assertEqual(telegram_user_model()._meta.db_table, "tg_users")
        self.assertEqual(event_model()._meta.db_table, "events")
