import csv

from django.core.management.base import BaseCommand

from teams.rollout import get_direct_permissions, get_staff


class Command(BaseCommand):
    help = "Print the permissions of staff as CSV. Fill in the last columns and pass it to assign_teams."

    def handle(self, **options):
        table = csv.writer(self.stdout)
        table.writerow(["email", "groups", "permissions", "team", "lead", "approved"])
        for user in get_staff().prefetch_related("groups"):
            groups = ", ".join(group.name for group in user.groups.all())
            permissions = ", ".join(sorted(get_direct_permissions(user)))
            table.writerow([user.email, groups, permissions, "", "", ""])
