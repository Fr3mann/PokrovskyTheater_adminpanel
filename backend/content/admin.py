from django.contrib import admin

from .models import Person, Session, Show, ShowPerson


class SessionInline(admin.TabularInline):
    model = Session
    extra = 3
    fields = ("datetime", "status", "price", "ticket_url")


class ShowPersonInline(admin.TabularInline):
    model = ShowPerson
    extra = 1
    fields = ("role", "person", "character_name", "order")
    autocomplete_fields = ("person",)
    verbose_name = "Участник"
    verbose_name_plural = "Персонал (актёры, постановщики, авторы)"


@admin.register(Person)
class PersonAdmin(admin.ModelAdmin):
    list_display = ("name", "photo")
    search_fields = ("name",)


@admin.register(Show)
class ShowAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "id",
        "stage",
        "is_premiere",
        "pushkin_card",
        "is_published",
    )
    list_display_links = ("title", "id")
    list_editable = ("is_published",)
    list_filter = (
        "is_published",
        "stage",
        "is_premiere",
        "pushkin_card",
    )
    search_fields = ("id", "title")
    inlines = (ShowPersonInline, SessionInline)
    save_on_top = True
