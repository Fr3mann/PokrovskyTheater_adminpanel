import django.core.validators
import django.db.models.deletion
from django.db import migrations, models

import content.models


class Migration(migrations.Migration):
    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="Show",
            fields=[
                (
                    "id",
                    models.SlugField(
                        max_length=100,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("title", models.CharField(max_length=255, verbose_name="Название")),
                ("author", models.CharField(max_length=255, verbose_name="Автор")),
                (
                    "director",
                    models.CharField(max_length=255, verbose_name="Постановщик"),
                ),
                (
                    "stage",
                    models.CharField(
                        choices=[("main", "Основная сцена"), ("small", "Малая сцена")],
                        max_length=5,
                        verbose_name="Сцена",
                    ),
                ),
                (
                    "stage_label",
                    models.CharField(
                        max_length=255, verbose_name="Название сцены для отображения"
                    ),
                ),
                (
                    "age_group",
                    models.CharField(
                        choices=[("adult", "Взрослым"), ("kids", "Детям")],
                        max_length=5,
                        verbose_name="Возрастная группа",
                    ),
                ),
                (
                    "age_rating",
                    models.CharField(max_length=10, verbose_name="Возрастное ограничение"),
                ),
                (
                    "duration",
                    models.CharField(max_length=100, verbose_name="Продолжительность"),
                ),
                ("is_premiere", models.BooleanField(default=False, verbose_name="Премьера")),
                (
                    "pushkin_card",
                    models.BooleanField(default=False, verbose_name="Пушкинская карта"),
                ),
                (
                    "rating",
                    models.CharField(
                        blank=True, default="", max_length=10, verbose_name="Рейтинг"
                    ),
                ),
                (
                    "badge_text",
                    models.CharField(max_length=255, verbose_name="Текст значка"),
                ),
                (
                    "short_hook",
                    models.CharField(max_length=300, verbose_name="Короткий анонс"),
                ),
                ("description", models.TextField(verbose_name="Полное описание")),
                ("highlight_note", models.TextField(verbose_name="Особенность спектакля")),
                (
                    "image",
                    models.ImageField(blank=True, upload_to="posters/", verbose_name="Афиша"),
                ),
                (
                    "is_published",
                    models.BooleanField(default=False, verbose_name="Опубликован"),
                ),
            ],
            options={
                "verbose_name": "Спектакль",
                "verbose_name_plural": "Спектакли",
                "db_table": "shows",
                "ordering": ("title",),
            },
        ),
        migrations.CreateModel(
            name="Session",
            fields=[
                (
                    "id",
                    models.CharField(
                        editable=False,
                        max_length=150,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("datetime", models.DateTimeField(verbose_name="Дата и время")),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("available", "Билеты доступны"),
                            ("sold_out", "Билеты проданы"),
                            ("canceled", "Сеанс отменён"),
                        ],
                        default="available",
                        max_length=9,
                        verbose_name="Статус",
                    ),
                ),
                (
                    "price",
                    models.IntegerField(
                        blank=True,
                        null=True,
                        validators=[django.core.validators.MinValueValidator(0)],
                        verbose_name="Цена, ₽",
                    ),
                ),
                (
                    "ticket_url",
                    models.URLField(
                        max_length=500,
                        validators=[content.models.validate_ticket_url],
                        verbose_name="Ссылка на билеты",
                    ),
                ),
                (
                    "show",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="sessions",
                        to="content.show",
                        verbose_name="Спектакль",
                    ),
                ),
            ],
            options={
                "verbose_name": "Сеанс",
                "verbose_name_plural": "Сеансы",
                "db_table": "sessions",
                "ordering": ("datetime",),
            },
        ),
    ]
