from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand
from django.db import transaction

from accounts.models import User
from teams.models import Team

PASSWORD = "demo"

GROUPS = {
    "Support": ["view_user", "block_user", "unblock_user"],
    "Data export": ["view_user", "export_user"],
    "Profile editors": ["view_user", "change_user"],
}

# Staff as it looks today: groups are assigned to people directly.
STAFF = {
    "support1@example.com": ["Support"],
    "support2@example.com": ["Support"],
    "senior@example.com": ["Support", "Data export"],
    "editor@example.com": ["Profile editors"],
    "newcomer@example.com": [],
    "inactive@example.com": ["Support"],
    "direct@example.com": ["Support"],  # also gets a permission bypassing groups
}

# Teams have no members yet. "assign_teams demo/teams.csv --apply" puts the staff into them.
TEAMS = {
    "Support": ["Support"],
    "Senior support": ["Support", "Data export"],
    "Profile editors": ["Profile editors"],
}

CUSTOMERS = [f"customer{number}@example.com" for number in range(1, 21)]


class Command(BaseCommand):
    help = "Create demo customers and staff with directly assigned groups. Safe to run again."

    @transaction.atomic
    def handle(self, *args, **options):
        permissions = {
            permission.codename: permission
            for permission in Permission.objects.filter(content_type__app_label="accounts")
        }
        groups = {}
        for name, codenames in GROUPS.items():
            groups[name], _ = Group.objects.get_or_create(name=name)
            groups[name].permissions.set([permissions[codename] for codename in codenames])

        for email, group_names in STAFF.items():
            user = self._get_or_create_user(email, is_staff=True, is_active=not email.startswith("inactive"))
            user.groups.set([groups[name] for name in group_names])
        User.objects.get(email="direct@example.com").user_permissions.set([permissions["export_user"]])

        for team_name, group_names in TEAMS.items():
            team, _ = Team.objects.get_or_create(name=team_name)
            team.groups.set([groups[name] for name in group_names])

        customers = [self._get_or_create_user(email) for email in CUSTOMERS]
        support = User.objects.get(email="support1@example.com")
        if not LogEntry.objects.filter(user=support).exists():
            LogEntry.objects.log_actions(support.pk, customers[:3], CHANGE, "Unblocked customer.")

        self.stdout.write(f"Done: {len(STAFF)} staff (password: {PASSWORD}), {len(CUSTOMERS)} customers.")

    def _get_or_create_user(self, email, **fields):
        user, created = User.objects.get_or_create(email=email, defaults=fields)
        if created:
            user.set_password(PASSWORD if user.is_staff else None)
            user.save(update_fields=["password"])
        return user
