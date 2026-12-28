from django.apps import apps
from django.contrib.admin.models import LogEntry
from django.contrib.contenttypes.models import ContentType
from django.core.management.base import CommandError

from teams.exports import ExportCommand


class Command(ExportCommand):
    help = "Export everything that was done with one object, even if the object is already deleted."

    def add_arguments(self, parser):
        parser.add_argument("model", help="For example accounts.user.")
        parser.add_argument("object_id", help="The number from the address of its page in the admin.")
        super().add_arguments(parser)

    def get_entries(self, model, object_id, **options):
        try:
            model_class = apps.get_model(model)
        except (LookupError, ValueError):
            raise CommandError(f"There is no model {model}. The format is accounts.user.") from None
        content_type = ContentType.objects.get_for_model(model_class, for_concrete_model=False)
        return LogEntry.objects.filter(content_type=content_type, object_id=object_id)
