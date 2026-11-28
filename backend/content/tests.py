from datetime import datetime, timedelta
from io import BytesIO
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone
from PIL import Image

from content.models import Show, Session, convert_poster_to_webp, validate_ticket_url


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


class SessionGenerateIdTests(TestCase):
    def test_two_sessions_on_same_moscow_day_receive_sequential_ids(self):
        show = Show.objects.create(
            id="karenina",
            title="Анна Каренина",
            author="Лев Толстой",
            director="Режиссёр",
            stage=Show.Stage.MAIN,
            stage_label="Основная сцена",
            age_group=Show.AgeGroup.ADULT,
            age_rating="16+",
            duration="3 часа",
            badge_text="",
            short_hook="Анонс",
            description="Описание",
            highlight_note="Особенность",
        )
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
