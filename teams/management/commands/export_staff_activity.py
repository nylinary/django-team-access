from django.contrib.admin.models import LogEntry
from django.core.management.base import CommandError

from accounts.models import User
from teams.exports import ExportCommand


class Command(ExportCommand):
    help = "Export everything that one staff user did in the admin."

    def add_arguments(self, parser):
        parser.add_argument("email")
        super().add_arguments(parser)

    def get_entries(self, email, **options):
        user = User.objects.filter(email=email).first()
        if user is None:
            raise CommandError(f"There is no user {email}.")
        return LogEntry.objects.filter(user=user)
