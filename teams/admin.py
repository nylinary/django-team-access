from django import forms
from django.contrib import admin
from django.contrib.auth.admin import GroupAdmin as BaseGroupAdmin
from django.contrib.auth.models import Group
from django.forms.formsets import DELETION_FIELD_NAME
from django.shortcuts import redirect

from accounts.models import User
from teams.audit import LoggedAdminMixin
from teams.models import Membership, MembershipEvent, Team
from teams.services import add_member, can_manage_team, get_led_team_id, remove_member

admin.site.unregister(Group)


@admin.register(Group)
class GroupAdmin(LoggedAdminMixin, BaseGroupAdmin):
    """Only superusers change groups. Otherwise `change_group` is enough to give yourself any right."""

    def has_add_permission(self, request):
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    has_delete_permission = has_change_permission


class MembershipForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:  # a member can be removed, but not replaced with another person
            self.fields["user"].disabled = True
            self.fields["user"].queryset = User.objects.filter(pk=self.instance.user_id)


class MembershipFormSet(forms.BaseInlineFormSet):
    can_remove_leads = False

    def add_fields(self, form, index):
        super().add_fields(form, index)
        if form.instance.is_lead and not self.can_remove_leads:
            # No checkbox on the page, and a forged value is ignored because the field is disabled.
            form.fields[DELETION_FIELD_NAME] = forms.BooleanField(
                required=False, disabled=True, widget=forms.HiddenInput
            )


class MembershipInline(admin.TabularInline):
    model = Membership
    form = MembershipForm
    formset = MembershipFormSet
    fields = ("user", "is_lead")
    ordering = ("-is_lead", "user__email")
    extra = 0
    verbose_name = "member"
    verbose_name_plural = "members"

    class Media:
        css = {"all": ["teams/members.css"]}

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("user", "team")

    def get_readonly_fields(self, request, obj=None):
        return () if request.user.is_superuser else ("is_lead",)

    def get_formset(self, request, obj=None, **kwargs):
        formset = super().get_formset(request, obj, **kwargs)
        formset.can_remove_leads = request.user.is_superuser
        return formset

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "user":
            free = User.objects.filter(is_staff=True, is_active=True, membership=None)
            kwargs["queryset"] = free.order_by("email")
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def has_view_permission(self, request, obj=None):
        return can_manage_team(request.user, obj)

    has_add_permission = has_delete_permission = has_view_permission

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser


class MembershipEventInline(admin.TabularInline):
    """The team history on the profile of a staff user. Whoever opens the profile sees it, nobody edits it."""

    model = MembershipEvent
    fk_name = "user"
    fields = readonly_fields = ("created_at", "action", "team_then", "actor")
    verbose_name_plural = "team history"

    class Media:
        css = {"all": ["teams/members.css"]}

    @admin.display(description="team")
    def team_then(self, event):
        """The name at that moment. If the team was renamed later, the current name helps to find it."""
        renamed = event.team.name != event.team_name
        return f"{event.team_name} (now {event.team.name})" if renamed else event.team_name

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("user", "team", "actor")

    def has_view_permission(self, request, obj=None):
        return True

    def has_add_permission(self, request, obj=None):
        return False

    has_change_permission = has_delete_permission = has_add_permission


@admin.register(Team)
class TeamAdmin(LoggedAdminMixin, admin.ModelAdmin):
    """Superusers manage teams. A lead opens only their own team and changes only its members."""

    list_display = ("name", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name",)
    fields = ("name", "description", "is_active", "groups")
    filter_horizontal = ("groups",)
    inlines = (MembershipInline,)

    def get_readonly_fields(self, request, obj=None):
        return () if request.user.is_superuser else self.fields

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
