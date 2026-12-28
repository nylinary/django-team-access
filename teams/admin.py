from django import forms
from django.contrib import admin
from django.contrib.auth.admin import GroupAdmin as BaseGroupAdmin
from django.contrib.auth.models import Group
from django.shortcuts import redirect

from accounts.models import User
from teams.audit import LoggedAdminMixin
from teams.models import Membership, Team
from teams.services import add_member, can_manage_team, get_led_team_id, remove_member

admin.site.unregister(Group)


@admin.register(Group)
class GroupAdmin(LoggedAdminMixin, BaseGroupAdmin):
    pass


class MembershipForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:  # a member can be removed, but not replaced with another person
            self.fields["user"].disabled = True
            self.fields["user"].queryset = User.objects.filter(pk=self.instance.user_id)


class MembershipInline(admin.TabularInline):
    model = Membership
    form = MembershipForm
    extra = 0
    verbose_name = "member"
    verbose_name_plural = "members"

    def get_queryset(self, request):
        members = super().get_queryset(request).select_related("user")
        # A lead does not get other leads here, so the form cannot remove them.
        return members if request.user.is_superuser else members.filter(is_lead=False)

    def get_fields(self, request, obj=None):
        return ("user", "is_lead") if request.user.is_superuser else ("user",)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "user":
            kwargs["queryset"] = User.objects.filter(is_staff=True, membership=None).order_by("email")
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def has_view_permission(self, request, obj=None):
        return can_manage_team(request.user, obj)

    has_add_permission = has_delete_permission = has_view_permission

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser


@admin.register(Team)
class TeamAdmin(LoggedAdminMixin, admin.ModelAdmin):
    """Superusers manage teams. A lead opens only their own team and changes only its members."""

    list_display = ("name", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name",)
    filter_horizontal = ("groups",)
    inlines = (MembershipInline,)

    def get_fields(self, request, obj=None):
        fields = ("name", "description", "is_active", "groups")
        return fields if request.user.is_superuser else (*fields, "leads")

    def get_readonly_fields(self, request, obj=None):
        return () if request.user.is_superuser else self.get_fields(request, obj)

    @admin.display(description="leads")
    def leads(self, team):
        return ", ".join(team.memberships.filter(is_lead=True).values_list("user__email", flat=True))

    def changelist_view(self, request, extra_context=None):
        team_id = None if request.user.is_superuser else get_led_team_id(request.user)
        if team_id:
            return redirect("admin:teams_team_change", team_id)
        return super().changelist_view(request, extra_context)

    def save_formset(self, request, form, formset, change):
        formset.save(commit=False)
        for membership in formset.deleted_objects:
            remove_member(membership, actor=request.user)
        for membership in formset.new_objects:
            add_member(membership, actor=request.user)
        for membership, _ in formset.changed_objects:
            membership.save()

    def has_module_permission(self, request):
        return can_manage_team(request.user)

    def has_view_permission(self, request, obj=None):
        return can_manage_team(request.user, obj)

    has_change_permission = has_view_permission

    def has_add_permission(self, request):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return False  # a team is deactivated, never deleted
