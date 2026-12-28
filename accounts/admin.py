from django.conf import settings
from django.contrib import admin
from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.http import JsonResponse

from accounts.models import User
from teams.admin import MembershipEventInline
from teams.audit import VIEW, LoggedAdminMixin, write_log

ACCESS_FIELDS = ("is_staff", "is_superuser", "groups", "user_permissions")


def can_edit(user, account):
    """Staff edit only customers. Otherwise `change_user` is enough to become a superuser."""
    return user.is_superuser or account is None or not (account.is_staff or account.is_superuser)


@admin.register(User)
class UserAdmin(LoggedAdminMixin, BaseUserAdmin):
    list_display = ("email", "name", "is_staff", "is_active", "is_blocked")
    list_filter = ("is_staff", "is_superuser", "is_active", "is_blocked")
    search_fields = ("email", "name")
    ordering = ("email",)
    show_full_result_count = False  # do not count all users a second time on every page of the list
    # is_blocked changes only through the protected actions below.
    readonly_fields = ("is_blocked", "last_login", "created_at")
    fieldsets = (
        (None, {"fields": ("email", "password", "name", "is_active", "is_blocked")}),
        ("Permissions", {"fields": ACCESS_FIELDS}),
        ("Important dates", {"fields": ("last_login", "created_at")}),
    )
    add_fieldsets = (
        (
            None,
            {"classes": ("wide",), "fields": ("email", "name", "usable_password", "password1", "password2")},
        ),
    )
    actions = ("block_customers", "unblock_customers", "export_customers")

    def get_inlines(self, request, obj):
        return [MembershipEventInline] if obj and obj.is_staff else []

    def get_list_filter(self, request):
        return (*self.list_filter, "membership__team" if settings.TEAM_PERMISSIONS else "groups")

    def get_fieldsets(self, request, obj=None):
        hidden = {"groups", "user_permissions"} if settings.TEAM_PERMISSIONS else set()
        if obj and not self.has_change_permission(request, obj):
            hidden.add("password")  # its "Reset password" button would only lead to a 403
        return [
            (title, {**options, "fields": [name for name in options["fields"] if name not in hidden]})
            for title, options in super().get_fieldsets(request, obj)
        ]

    def get_readonly_fields(self, request, obj=None):
        fields = super().get_readonly_fields(request, obj)
        return fields if request.user.is_superuser else (*fields, *ACCESS_FIELDS)

    def has_change_permission(self, request, obj=None):
        return super().has_change_permission(request, obj) and can_edit(request.user, obj)

    def has_delete_permission(self, request, obj=None):
        allowed = super().has_delete_permission(request, obj) and can_edit(request.user, obj)
        # Django deletes log entries together with their author, so the author has to stay.
        return allowed and not (obj and LogEntry.objects.filter(user=obj).exists())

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
        write_log(request.user, customers, VIEW, "Exported customer data.")
        fields = ("id", "email", "name", "is_active", "is_blocked", "created_at")
        data = [{field: getattr(customer, field) for field in fields} for customer in customers]
        return JsonResponse(
            data, safe=False, headers={"Content-Disposition": 'attachment; filename="customers.json"'}
        )

    def _set_blocked(self, request, queryset, blocked, message):
        customers = list(queryset.filter(is_staff=False))
        User.objects.filter(pk__in=[customer.pk for customer in customers]).update(is_blocked=blocked)
        write_log(request.user, customers, CHANGE, message)
