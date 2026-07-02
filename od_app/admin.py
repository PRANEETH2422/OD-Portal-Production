from django.contrib import admin
from .models import ODApplication

@admin.register(ODApplication)
class ODApplicationAdmin(admin.ModelAdmin):
    list_display = ('student', 'from_date', 'to_date', 'advisor_status', 'chairperson_status', 'principal_status', 'created_at')
    list_filter = ('advisor_status', 'chairperson_status', 'principal_status')
    search_fields = ('student__username', 'reason')
    readonly_fields = ('created_at', 'updated_at')
