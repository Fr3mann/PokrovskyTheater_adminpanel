from django.contrib import admin

from .models import Session, Show


class SessionInline(admin.TabularInline):
    model = Session
    extra = 3
    fields = ("datetime", "status", "price", "ticket_url")


@admin.register(Show)
class ShowAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "id",
        "stage",
        "age_group",
        "is_premiere",
        "pushkin_card",
        "is_published",
    )
    list_display_links = ("title", "id")
    list_editable = ("is_published",)
    list_filter = (
        "is_published",
        "stage",
        "age_group",
        "is_premiere",
        "pushkin_card",
    )
    search_fields = ("id", "title", "author", "director")
    inlines = (SessionInline,)
    save_on_top = True
