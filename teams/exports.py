"""What all export commands have in common: the period, the format and the columns."""

import csv
import json
from datetime import datetime, timedelta

from django.contrib.admin.models import ADDITION, CHANGE, DELETION, LogEntry
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils.timezone import make_aware

from teams.audit import VIEW

ACTIONS = {ADDITION: "add", CHANGE: "change", DELETION: "delete", VIEW: "view"}

COLUMNS = (
    "id",
    "time",
    "user_id",
    "user",
    "team_id",
    "team",
    "action",
    "object_type",
    "object_id",
    "object",
    "message",
)


def day(value):
    return make_aware(datetime.strptime(value, "%Y-%m-%d"))


def describe(entry):
    """One exported record. The team is the one its author was in at the moment of the action."""
    label = getattr(entry, "team_label", None)  # records made before the rollout have no label
    content_type = entry.content_type
    return {
        "id": entry.pk,
        "time": entry.action_time.isoformat(),
        "user_id": entry.user_id,
        "user": entry.user.email,
        "team_id": label.team_id if label else None,
        "team": label.team_name if label else "",
        "action": ACTIONS.get(entry.action_flag, entry.action_flag),
        "object_type": f"{content_type.app_label}.{content_type.model}" if content_type else "",
        "object_id": entry.object_id,
        "object": entry.object_repr,
        "message": entry.get_change_message(),
    }


def escape_formula(value):
    """A spreadsheet runs a cell that starts like a formula, and an email of a customer may start like one."""
    is_formula = isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r"))
    return f"'{value}" if is_formula else value


def write_csv(output, records):
    table = csv.DictWriter(output, COLUMNS)
    table.writeheader()
    for record in records:
        table.writerow({name: escape_formula(value) for name, value in record.items()})


def write_json(output, records):
    """An array with one record per line."""
    output.write("[", ending="")
    for index, record in enumerate(records):
        separator = ",\n" if index else "\n"
        output.write(separator + json.dumps(record, ensure_ascii=False), ending="")
    output.write("\n]")


FORMATS = {"csv": write_csv, "json": write_json}


class ExportCommand(BaseCommand):
    """Writes log entries to stdout one by one, the oldest first. A command chooses them in get_entries()."""

    def add_arguments(self, parser):
        parser.add_argument("--from", type=day, help="First day of the period, for example 2026-12-01.")
        parser.add_argument("--to", type=day, help="Last day of the period. It is included.")
        parser.add_argument("--format", choices=FORMATS, default="csv")

    @transaction.atomic  # without it PostgreSQL saves the whole result to disk before the first row
    def handle(self, **options):
        start, end = options["from"], options["to"]
        if start and end and start > end:
            raise CommandError("The period ends before it starts.")
        entries = self.get_entries(**options).select_related("user", "content_type", "team_label")
        if start:
            entries = entries.filter(action_time__gte=start)
        if end:
            entries = entries.filter(action_time__lt=end + timedelta(days=1))
        records = map(describe, entries.order_by("action_time", "pk").iterator())
        FORMATS[options["format"]](self.stdout, records)

    def get_entries(self, **options):
        return LogEntry.objects.all()
