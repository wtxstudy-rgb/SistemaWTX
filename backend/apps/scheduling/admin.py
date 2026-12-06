from django.contrib import admin

from .models import Appointment, Professional, Service, WorkingHours

admin.site.register(Service)
admin.site.register(Professional)
admin.site.register(WorkingHours)


@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    list_display = ("start", "professional", "service", "status", "company")
    list_filter = ("status",)
