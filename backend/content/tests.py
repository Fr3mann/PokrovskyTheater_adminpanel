from datetime import datetime, timedelta
from io import BytesIO
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone
from PIL import Image

from content.models import (
    Person,
    Session,
    Show,
    ShowPerson,
    convert_poster_to_webp,
    validate_ticket_url,
)


def make_png(width, height, name="poster.png"):
    output = BytesIO()
    Image.new("RGB", (width, height), color="red").save(output, format="PNG")
    return SimpleUploadedFile(name, output.getvalue(), content_type="image/png")


class ConvertPosterToWebpTests(SimpleTestCase):
    def test_valid_png_is_resized_to_1600_by_900_webp(self):
        result = convert_poster_to_webp(make_png(2000, 1125))

        self.assertEqual(result.name, "poster.webp")
        with Image.open(result) as poster:
            self.assertEqual(poster.format, "WEBP")
            self.assertEqual(poster.size, (1600, 900))

    def test_image_with_non_16_by_9_ratio_is_rejected(self):
        with self.assertRaises(ValidationError):
            convert_poster_to_webp(make_png(1200, 1200))

    def test_corrupted_png_is_rejected(self):
        upload = SimpleUploadedFile(
            "broken.png", b"not a valid PNG", content_type="image/png"
        )

        with self.assertRaises(ValidationError):
            convert_poster_to_webp(upload)


class ValidateTicketUrlTests(SimpleTestCase):
    def test_https_url_from_allowed_domain_is_accepted(self):
        validate_ticket_url("https://bilet.mos.ru/event/123")

    def test_ftp_url_from_allowed_domain_is_rejected(self):
        with self.assertRaises(ValidationError):
            validate_ticket_url("ftp://bilet.mos.ru/event/123")

    def test_http_url_from_allowed_domain_is_rejected(self):
        with self.assertRaises(ValidationError):
            validate_ticket_url("http://bilet.mos.ru/event/123")


def build_show(**overrides):
    data = {
        "title": "Анна Каренина",
        "stage": Show.Stage.MAIN,
        "stage_label": "Основная сцена",
        "age_rating": "16+",
        "badge_text": "Премьера сезона",
        "short_hook": "Анонс",
        "description": "Описание",
    }
    data.update(overrides)
    return Show(**data)


class ShowConfigurationTests(SimpleTestCase):
    def test_rating_and_highlight_note_are_removed(self):
        field_names = {field.name for field in Show._meta.get_fields()}

        self.assertNotIn("rating", field_names)
        self.assertNotIn("highlight_note", field_names)

    def test_duration_and_age_group_are_removed(self):
        field_names = {field.name for field in Show._meta.get_fields()}

        self.assertNotIn("duration", field_names)
        self.assertNotIn("age_group", field_names)

    def test_image_is_labeled_as_poster(self):
        self.assertEqual(Show._meta.get_field("image").verbose_name, "Постер")

    def test_id_is_not_editable(self):
        self.assertFalse(Show._meta.get_field("id").editable)

    def test_badge_text_has_clear_label_and_examples(self):
        field = Show._meta.get_field("badge_text")

        self.assertEqual(field.verbose_name, "Подпись в карточке")
        self.assertIn("Премьера сезона", field.help_text)

    def test_badge_text_is_optional(self):
        self.assertTrue(Show._meta.get_field("badge_text").blank)

    def test_price_supports_kopecks_and_rejects_negatives(self):
        field = Session._meta.get_field("price")

        self.assertEqual(field.decimal_places, 2)
        with self.assertRaises(ValidationError):
            Session(price="-1.00").full_clean(exclude=["id", "show"])


class ShowGenerateIdTests(TestCase):
    def test_id_is_generated_from_russian_title(self):
        show = build_show(title="Анна Каренина")

        show.save()

        self.assertEqual(show.id, "anna-karenina")

    def test_duplicate_title_receives_sequential_id(self):
        build_show(id="anna-karenina").save()
        duplicate = build_show()

        duplicate.save()

        self.assertEqual(duplicate.id, "anna-karenina-2")


class SessionGenerateIdTests(TestCase):
    def test_two_sessions_on_same_moscow_day_receive_sequential_ids(self):
        show = build_show(id="karenina")
        show.save()
        session_datetime = timezone.make_aware(
            datetime(2026, 12, 19, 19, 0),
            timezone.get_default_timezone(),
        )

        first_session = Session.objects.create(
            show=show,
            datetime=session_datetime,
            ticket_url="https://bilet.mos.ru/event/123",
        )
        second_session = Session.objects.create(
            show=show,
            datetime=session_datetime + timedelta(hours=1),
            ticket_url="https://bilet.mos.ru/event/123",
        )

        self.assertEqual(first_session.id, "karenina-1912")
        self.assertEqual(second_session.id, "karenina-1912-2")


class ShowApiTests(TestCase):
    def setUp(self):
        self.show = build_show(is_published=True)
        self.show.save()
        self.session_datetime = timezone.make_aware(
            datetime(2026, 12, 19, 19, 0),
            timezone.get_default_timezone(),
        )

    def make_session(self, **overrides):
        data = {
            "show": self.show,
            "datetime": self.session_datetime,
            "ticket_url": "https://bilet.mos.ru/event/123",
        }
        data.update(overrides)
        return Session.objects.create(**data)

    def get_shows(self):
        response = self.client.get("/api/shows/")

        self.assertEqual(response.status_code, 200)
        return response.json()["shows"]

    def test_only_published_shows_are_returned(self):
        draft = build_show(title="Черновик", is_published=False)
        draft.save()

        shows = self.get_shows()

        self.assertEqual([show["id"] for show in shows], [self.show.id])

    def test_catalog_is_cached_for_one_minute(self):
        response = self.client.get("/api/shows/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Cache-Control"], "max-age=60")

    def test_canceled_and_past_sessions_are_excluded(self):
        available = self.make_session(price="1500.00")
        self.make_session(
            datetime=self.session_datetime + timedelta(days=1),
            status=Session.Status.CANCELED,
        )
        self.make_session(
            datetime=self.session_datetime + timedelta(days=2),
            status=Session.Status.SOLD_OUT,
        )
        self.make_session(datetime=timezone.now() - timedelta(days=365))

        shows = self.get_shows()
        session_ids = [session["id"] for session in shows[0]["sessions"]]

        self.assertEqual(len(session_ids), 2)
        self.assertIn(available.id, session_ids)

    def test_session_serialization_format_and_price(self):
        self.make_session(price="1500.00")
        self.make_session(
            datetime=self.session_datetime + timedelta(days=1),
            price="1500.50",
        )

        shows = self.get_shows()
        first, second = shows[0]["sessions"]

        self.assertEqual(first["dateLabel"], "19 дек, сб")
        self.assertEqual(first["time"], "19:00")
        self.assertEqual(first["month"], "dec")
        self.assertEqual(first["year"], 2026)
        self.assertEqual(first["price"], 1500)
        self.assertEqual(second["price"], 1500.5)
        self.assertEqual(
            first["ticketUrl"], "https://bilet.mos.ru/event/123"
        )

    def test_persons_are_serialized_into_author_director_and_actors(self):
        author = Person.objects.create(name="Лев Толстой")
        director = Person.objects.create(name="Дмитрий Бикбаев")
        actor = Person.objects.create(name="Актёр Иванов")
        ShowPerson.objects.create(
            show=self.show, person=author, role=ShowPerson.Role.AUTHOR
        )
        ShowPerson.objects.create(
            show=self.show, person=director, role=ShowPerson.Role.DIRECTOR
        )
        ShowPerson.objects.create(
            show=self.show, person=actor, role=ShowPerson.Role.ACTOR
        )

        shows = self.get_shows()

        self.assertEqual(shows[0]["author"], "Лев Толстой")
        self.assertEqual(shows[0]["director"], "Дмитрий Бикбаев")
        self.assertEqual(
            shows[0]["actors"], [{"name": "Актёр Иванов", "photo": None}]
        )

    def test_image_is_absolute_url(self):
        self.show.image.save("test-poster.webp", make_png(1600, 900), save=True)

        shows = self.get_shows()

        self.assertTrue(
            shows[0]["image"].startswith(
                "http://testserver/media/posters/"
            )
        )


@override_settings(DEBUG=False)
class MediaServingTests(TestCase):
    def test_media_file_is_served_with_original_content_when_debug_is_false(self):
        poster_content = b"real poster content"
        posters_directory = Path(settings.MEDIA_ROOT) / "posters"
        posters_directory.mkdir(parents=True, exist_ok=True)
        (posters_directory / "served-poster.webp").write_bytes(poster_content)

        response = self.client.get("/media/posters/served-poster.webp")

        self.assertEqual(response.status_code, 200)
        response_content = (
            b"".join(response.streaming_content)
            if response.streaming
            else response.content
        )
        self.assertEqual(response_content, poster_content)
