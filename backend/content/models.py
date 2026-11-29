from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import UploadedFile
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone
from django.utils.text import slugify
from PIL import Image, ImageOps, UnidentifiedImageError


ALLOWED_TICKET_HOSTS = {"bilet.mos.ru", "tickets-external.mos.ru"}
POSTER_FORMATS = {"JPEG", "PNG", "WEBP"}
POSTER_RATIO = 16 / 9
POSTER_MAX_WIDTH = 1600
CYRILLIC_TRANSLITERATION = str.maketrans(
    {
        "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e",
        "ё": "e", "ж": "zh", "з": "z", "и": "i", "й": "y", "к": "k",
        "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r",
        "с": "s", "т": "t", "у": "u", "ф": "f", "х": "h", "ц": "ts",
        "ч": "ch", "ш": "sh", "щ": "sch", "ъ": "", "ы": "y", "ь": "",
        "э": "e", "ю": "yu", "я": "ya",
    }
)


def validate_ticket_url(value):
    ticket_url = urlsplit(value)
    if (
        ticket_url.scheme != "https"
        or ticket_url.hostname not in ALLOWED_TICKET_HOSTS
    ):
        raise ValidationError(
            "Ссылка должна использовать HTTPS и вести на bilet.mos.ru или "
            "tickets-external.mos.ru."
        )


def convert_poster_to_webp(upload):
    output = BytesIO()
    try:
        upload.seek(0)
        with Image.open(upload) as source:
            if source.format not in POSTER_FORMATS:
                raise ValidationError("Постер должна быть изображением JPG, PNG или WebP.")
            source.load()
            poster = ImageOps.exif_transpose(source)
            width, height = poster.size
            if not height or abs(width / height - POSTER_RATIO) > POSTER_RATIO * 0.01:
                raise ValidationError("Постер должна иметь соотношение сторон 16:9.")
            if poster.mode not in {"RGB", "RGBA"}:
                mode = "RGBA" if "transparency" in poster.info else "RGB"
                poster = poster.convert(mode)
            if width > POSTER_MAX_WIDTH:
                resized_height = round(height * POSTER_MAX_WIDTH / width)
                poster = poster.resize(
                    (POSTER_MAX_WIDTH, resized_height), Image.Resampling.LANCZOS
                )
            poster.save(output, format="WEBP", quality=85)
    except ValidationError:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as exc:
        raise ValidationError(
            "Не удалось обработать постер. Загрузите корректный JPG, PNG или WebP."
        ) from exc

    filename = Path(upload.name or "poster").stem or "poster"
    return ContentFile(output.getvalue(), name=f"{filename}.webp")


class Show(models.Model):
    class Stage(models.TextChoices):
        MAIN = "main", "Основная сцена"
        SMALL = "small", "Малая сцена"

    class AgeGroup(models.TextChoices):
        ADULT = "adult", "Взрослым"
        KIDS = "kids", "Детям"

    id = models.SlugField("ID", max_length=100, primary_key=True, editable=False)
    title = models.CharField("Название", max_length=255)
    author = models.CharField("Автор", max_length=255)
    director = models.CharField("Постановщик", max_length=255)
    stage = models.CharField("Сцена", max_length=5, choices=Stage.choices)
    stage_label = models.CharField("Название сцены для отображения", max_length=255)
    age_group = models.CharField(
        "Возрастная группа", max_length=5, choices=AgeGroup.choices
    )
    age_rating = models.CharField("Возрастное ограничение", max_length=10)
    duration = models.CharField("Продолжительность", max_length=100)
    is_premiere = models.BooleanField("Премьера", default=False)
    pushkin_card = models.BooleanField("Пушкинская карта", default=False)
    badge_text = models.CharField(
        "Подпись в карточке",
        max_length=255,
        help_text="Например: «Премьера сезона», «Хит театра», «Для всей семьи».",
    )
    short_hook = models.CharField("Короткий анонс", max_length=300)
    description = models.TextField("Полное описание")
    image = models.ImageField("Постер", upload_to="posters/", blank=True)
    is_published = models.BooleanField("Опубликован", default=False)

    class Meta:
        db_table = "shows"
        verbose_name = "Спектакль"
        verbose_name_plural = "Спектакли"
        ordering = ("title",)

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        if not self.id:
            self.id = self.generate_id()
        super().save(*args, **kwargs)

    def generate_id(self):
        transliterated_title = self.title.lower().translate(CYRILLIC_TRANSLITERATION)
        base_id = slugify(transliterated_title)[:100] or "show"
        candidate = base_id
        suffix = 2
        while type(self)._default_manager.filter(pk=candidate).exists():
            suffix_text = f"-{suffix}"
            candidate = f"{base_id[:100 - len(suffix_text)]}{suffix_text}"
            suffix += 1
        return candidate

    def clean(self):
        # Валидация и конвертация постеров выполняются через формы админки; при
        # программном создании на этапах 3–4 необходимо явно вызвать full_clean().
        super().clean()
        errors = {}
        if self.is_published and not self.image:
            errors["image"] = "Для публикации спектакля необходимо загрузить постер."
        upload = getattr(self.image, "_file", None)
        if self.image and isinstance(upload, UploadedFile):
            try:
                self.image = convert_poster_to_webp(upload)
            except ValidationError as exc:
                errors["image"] = exc.messages
        if errors:
            raise ValidationError(errors)


class Session(models.Model):
    class Status(models.TextChoices):
        AVAILABLE = "available", "Билеты доступны"
        SOLD_OUT = "sold_out", "Билеты проданы"
        CANCELED = "canceled", "Сеанс отменён"

    id = models.CharField("ID", max_length=150, primary_key=True, editable=False)
    show = models.ForeignKey(
        Show,
        on_delete=models.CASCADE,
        related_name="sessions",
        verbose_name="Спектакль",
    )
    datetime = models.DateTimeField("Дата и время")
    status = models.CharField(
        "Статус", max_length=9, choices=Status.choices, default=Status.AVAILABLE
    )
    price = models.IntegerField(
        "Цена, ₽", null=True, blank=True, validators=[MinValueValidator(0)]
    )
    ticket_url = models.URLField(
        "Ссылка на билеты", max_length=500, validators=[validate_ticket_url]
    )

    class Meta:
        db_table = "sessions"
        verbose_name = "Сеанс"
        verbose_name_plural = "Сеансы"
        ordering = ("datetime",)

    def __str__(self):
        return f"{self.show} — {self.datetime:%d.%m.%Y %H:%M}"

    def save(self, *args, **kwargs):
        if not self.id:
            self.id = self.generate_id()
        super().save(*args, **kwargs)

    def generate_id(self):
        # Проверка уникальности неатомарна; это допустимо при одном администраторе.
        # ID остаётся стабильным при переносе даты, что важно для аналитики этапа 4.
        session_datetime = self.datetime
        if timezone.is_aware(session_datetime):
            session_datetime = timezone.localtime(session_datetime)
        base_id = f"{self.show_id}-{session_datetime:%d%m}"
        candidate = base_id
        suffix = 2
        while type(self)._default_manager.filter(pk=candidate).exists():
            candidate = f"{base_id}-{suffix}"
            suffix += 1
        return candidate
