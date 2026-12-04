from django.contrib import admin
from .models import Event, FamilyGroup, Personnel, Sector, Redemption, ServiceSlot


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "date")
    readonly_fields = ("code",)


class ReadOnlyAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(FamilyGroup)
class GroupAdmin(ReadOnlyAdmin):
    list_display = ("name", "rut", "event", "sector", "capacity")
    search_fields = ("rut", "name")
    list_filter = ("event", "sector")


@admin.register(Redemption)
class RedemptionAdmin(ReadOnlyAdmin):
    list_display = ("group", "service", "quantity", "operator", "created_at")
    list_filter = ("service", "group__event")
    search_fields = ("group__rut", "group__name")


@admin.register(Personnel)
class PersonnelAdmin(ReadOnlyAdmin):
    list_display = ("rut", "name")
    search_fields = ("rut", "name")


@admin.register(Sector)
class SectorAdmin(ReadOnlyAdmin):
    list_display = ("code", "name")
    search_fields = ("code", "name")


admin.site.register(ServiceSlot, ReadOnlyAdmin)
admin.site.site_header = "Control de actividad"
