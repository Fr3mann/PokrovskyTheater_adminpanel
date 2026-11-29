from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("content", "0003_person_remove_show_age_group_remove_show_author_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="show",
            name="genre",
            field=models.CharField(
                blank=True, default="", max_length=100, verbose_name="Жанр",
            ),
        ),
        migrations.AddField(
            model_name="show",
            name="duration",
            field=models.CharField(
                blank=True,
                default="",
                help_text="Например: «2 ч 45 мин · 1 антракт».",
                max_length=100,
                verbose_name="Длительность",
            ),
        ),
        migrations.AddField(
            model_name="showperson",
            name="character_name",
            field=models.CharField(
                blank=True,
                default="",
                help_text="Отображается для актёров в составе спектакля.",
                max_length=255,
                verbose_name="Имя персонажа",
            ),
        ),
    ]
