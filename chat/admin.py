from django.contrib import admin

from .models import QueryLog


# read only, these are logs so nobody should be editing them by hand
@admin.register(QueryLog)
class QueryLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "status", "intent", "mode", "latency_ms", "retrieval_ms", "llm_ms", "question")
    list_filter = ("status", "intent", "mode")
    search_fields = ("question", "error")
    date_hierarchy = "created_at"
    readonly_fields = [f.name for f in QueryLog._meta.fields]

    def has_add_permission(self, request):
        return False
