from django.conf import settings
from django.contrib.admin.models import LogEntry
from django.contrib.auth.models import Group
from django.db import models


class Team(models.Model):
    name = models.CharField(max_length=150, unique=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(
        "active", default=True, help_text="An inactive team gives no permissions to its members."
    )
    groups = models.ManyToManyField(
        Group,
        blank=True,
        related_name="teams",
        help_text="Every member gets the permissions of these groups.",
    )

    class Meta:
        ordering = ("name",)

    def __str__(self):
        return self.name


class Membership(models.Model):
    """The current team of a staff user. One row per user, so nobody can be in two teams."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="membership")
    team = models.ForeignKey(Team, on_delete=models.PROTECT, related_name="memberships")
    is_lead = models.BooleanField("lead", default=False)

    def __str__(self):
        return f"{self.user} in {self.team}"


class MembershipEvent(models.Model):
    """The history of joining and leaving teams. Rows are only added, never changed."""

    class Action(models.TextChoices):
        ADDED = "added", "Added"
        REMOVED = "removed", "Removed"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="membership_events"
    )
    team = models.ForeignKey(Team, on_delete=models.PROTECT, related_name="membership_events")
    team_name = models.CharField(max_length=150, help_text="Team name at the moment this record was created.")
    action = models.CharField(max_length=10, choices=Action.choices)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        help_text="Who made the change. Empty if it was the rollout command.",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at", "-pk")

    def __str__(self):
        return f"{self.user}: {self.action} ({self.team_name})"


class LogEntryTeam(models.Model):
    """The team of the author of an admin log entry, as it was at the moment of the action."""

    log_entry = models.OneToOneField(
        LogEntry, on_delete=models.PROTECT, primary_key=True, related_name="team_label"
    )
    team = models.ForeignKey(Team, on_delete=models.PROTECT, null=True, related_name="+")
    team_name = models.CharField(
        max_length=150, blank=True, help_text="Team name at the moment this record was created."
    )

    def __str__(self):
        return self.team_name
