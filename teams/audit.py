"""All admin log entries are written here, so each one keeps the team of its author."""

from django.contrib.admin.models import ADDITION, CHANGE, DELETION, LogEntry
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import PermissionDenied
from django.db import transaction

from teams.models import LogEntryTeam, Team

VIEW = 4  # Django has flags only for adding, changing and deleting.


@transaction.atomic
def write_log(user, objects, action_flag, message=""):
    entries = LogEntry.objects.log_actions(user.pk, objects, action_flag, message)
    save_team(user, entries)
    return entries


@transaction.atomic
def write_list_view(user, model):
    """Opening a list is one action and has no single object."""
    entry = LogEntry.objects.create(
        user=user,
        content_type=ContentType.objects.get_for_model(model, for_concrete_model=False),
        object_repr=model._meta.verbose_name_plural,
        action_flag=VIEW,
        change_message="Viewed the list.",
    )
    save_team(user, [entry])


def get_team(user):
    return Team.objects.filter(memberships__user=user).first()


def save_team(user, entries):
    team = get_team(user)
    LogEntryTeam.objects.bulk_create(
        LogEntryTeam(log_entry=entry, team=team, team_name=team.name if team else "") for entry in entries
    )


def is_page(request, response):
    """An opened page, not a submitted form or a redirect."""
    return request.method == "GET" and response.status_code == 200


class LoggedAdminMixin:
    """Logs reads as well as writes. Every ModelAdmin of the project must use it."""

    object_history_template = "teams/object_history.html"

    def log_addition(self, request, obj, message):
        return write_log(request.user, [obj], ADDITION, message)[0]

    def log_change(self, request, obj, message):
        return write_log(request.user, [obj], CHANGE, message)[0]

    def log_deletions(self, request, queryset):
        return write_log(request.user, queryset, DELETION)

    @transaction.atomic  # a bulk action is saved together with its log entries
    def changelist_view(self, request, extra_context=None):
        self.refuse_forbidden_action(request)
        response = super().changelist_view(request, extra_context)
        if is_page(request, response):
            write_list_view(request.user, self.model)
        return response

    def refuse_forbidden_action(self, request):
        """Django ignores an action without permission silently. Refuse it openly, so that it is logged."""
        for action in request.POST.getlist("action"):
            if action and action not in self.get_actions(request):
                raise PermissionDenied(f"action {action!r}")

    def change_view(self, request, object_id, form_url="", extra_context=None):
        response = super().change_view(request, object_id, form_url, extra_context)
        if is_page(request, response):
            write_log(request.user, [response.context_data["original"]], VIEW, "Viewed.")
        return response

    def history_view(self, request, object_id, extra_context=None):
        response = super().history_view(request, object_id, extra_context)
        if is_page(request, response):
            page = response.context_data["action_list"]
            page.object_list = list(page.object_list.select_related("user", "team_label"))
            write_log(request.user, [response.context_data["object"]], VIEW, "Viewed the history.")
        return response
