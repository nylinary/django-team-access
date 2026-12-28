from django.contrib import admin
from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.db import transaction
from django.http import JsonResponse

from accounts.models import User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ("email", "name", "is_staff", "is_active", "is_blocked")
    list_filter = ("is_staff", "is_superuser", "is_active", "is_blocked", "groups")
    search_fields = ("email", "name")
    ordering = ("email",)
    # is_blocked changes only through the protected actions below.
    readonly_fields = ("is_blocked", "last_login", "created_at")
    fieldsets = (
        (None, {"fields": ("email", "password", "name", "is_active", "is_blocked")}),
        ("Permissions", {"fields": ("is_staff", "is_superuser", "groups", "user_permissions")}),
        ("Important dates", {"fields": ("last_login", "created_at")}),
    )
    add_fieldsets = (
        (
            None,
            {"classes": ("wide",), "fields": ("email", "name", "usable_password", "password1", "password2")},
        ),
    )
    actions = ("block_customers", "unblock_customers", "export_customers")

    def has_block_permission(self, request):
        return request.user.has_perm("accounts.block_user")

    def has_unblock_permission(self, request):
        return request.user.has_perm("accounts.unblock_user")

    def has_export_permission(self, request):
        return request.user.has_perm("accounts.export_user")

    @admin.action(description="Block selected customers", permissions=["block"])
    def block_customers(self, request, queryset):
        self._set_blocked(request, queryset, True, "Blocked customer.")

    @admin.action(description="Unblock selected customers", permissions=["unblock"])
    def unblock_customers(self, request, queryset):
        self._set_blocked(request, queryset, False, "Unblocked customer.")

    @admin.action(description="Export data of selected customers", permissions=["export"])
    def export_customers(self, request, queryset):
        customers = list(queryset.filter(is_staff=False))
        LogEntry.objects.log_actions(request.user.pk, customers, CHANGE, "Exported customer data.")
        fields = ("id", "email", "name", "is_active", "is_blocked", "created_at")
        data = [{field: getattr(customer, field) for field in fields} for customer in customers]
        return JsonResponse(
            data, safe=False, headers={"Content-Disposition": 'attachment; filename="customers.json"'}
        )

    @transaction.atomic
    def _set_blocked(self, request, queryset, blocked, message):
        customers = list(queryset.filter(is_staff=False))
        User.objects.filter(pk__in=[customer.pk for customer in customers]).update(is_blocked=blocked)
        LogEntry.objects.log_actions(request.user.pk, customers, CHANGE, message)
