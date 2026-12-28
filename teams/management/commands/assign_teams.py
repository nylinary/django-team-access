import csv
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import User
from teams.models import Membership, Team
from teams.rollout import describe_difference, get_staff
from teams.services import add_member

COLUMNS = ("email", "team", "lead", "approved")


class Command(BaseCommand):
    help = (
        "Put staff into teams from a CSV file with the columns email, team, lead and approved. "
        "Refuses if anyone would lose or get permissions and this is not approved in the file."
    )

    def add_arguments(self, parser):
        parser.add_argument("file", type=Path)
        parser.add_argument("--apply", action="store_true", help="Save the teams. By default only check.")

    @transaction.atomic
    def handle(self, **options):
        """The check is a rehearsal: put people into teams, compare permissions, roll everything back."""
        rows = read_rows(options["file"])
        problems = [problem for row in rows if (problem := put_into_team(row))]
        approved = {row["email"] for row in rows if row["approved"] == "yes"}
        for user in get_staff().select_related("membership__team"):
            if difference := describe_difference(user):
                team = user.membership.team if hasattr(user, "membership") else "no team"
                line = f"{user.email} ({team}): {difference}"
                if user.email in approved:
                    self.stdout.write(f"Approved: {line}")
                else:
                    problems.append(line)

        if problems:
            raise CommandError("\n".join(["Nothing is saved.", *problems]))
        if options["apply"]:
            self.stdout.write(f"Saved. Staff in teams: {Membership.objects.count()}.")
        else:
            transaction.set_rollback(True)
            self.stdout.write("The list is correct. Nothing is saved, add --apply to save it.")


def read_rows(path):
    with path.open(newline="", encoding="utf-8-sig") as file:  # Excel puts a BOM at the beginning
        reader = csv.DictReader(file, restval="")
        if missing := [name for name in COLUMNS if name not in (reader.fieldnames or ())]:
            raise CommandError(f"The file has no columns: {', '.join(missing)}.")
        return [{name: row[name].strip() for name in COLUMNS} for row in reader]


def put_into_team(row):
    """Returns what is wrong with the row, or nothing."""
    user = User.objects.filter(email=row["email"], is_staff=True).first()
    if user is None:
        return f"{row['email']}: is not a staff user"
    if {row["lead"], row["approved"]} - {"yes", ""}:
        return f"{user}: lead and approved must be yes or empty"
    if not row["team"]:
        return None
    team = Team.objects.filter(name=row["team"], is_active=True).first()
    if team is None:
        return f"{user}: there is no active team {row['team']}"
    is_lead = row["lead"] == "yes"
    current = Membership.objects.filter(user=user).first()
    if current is None:
        add_member(Membership(user=user, team=team, is_lead=is_lead), actor=None)
    elif (current.team, current.is_lead) != (team, is_lead):
        return f"{user}: is already {'a lead' if current.is_lead else 'a member'} of {current.team}"
    return None
