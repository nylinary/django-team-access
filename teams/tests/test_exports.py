import csv
import json
from io import StringIO

import pytest
from django.contrib.admin.models import CHANGE, LogEntry
from django.core.management import CommandError, call_command

from accounts.models import User
from teams.audit import write_list_view, write_log
from teams.models import Membership, Team

pytestmark = pytest.mark.django_db


def make_staff(name, team_name):
    user = User.objects.create_user(f"{name}@example.com", "secret", is_staff=True)
    Membership.objects.create(user=user, team=Team.objects.create(name=team_name))
    return user


@pytest.fixture
def anna():
    return make_staff("anna", "Support")


@pytest.fixture
def customer():
    return User.objects.create_user("customer@example.com", "secret")


def run(command, *arguments):
    output = StringIO()
    call_command(command, *arguments, stdout=output)
    return output.getvalue()


def export(command, *arguments):
    """The exported records. Both formats must contain the same."""
    records = json.loads(run(command, *arguments, "--format", "json"))
    rows = list(csv.DictReader(StringIO(run(command, *arguments))))
    assert rows == [
        {name: "" if value is None else str(value) for name, value in record.items()} for record in records
    ]
    return records


def test_record_keeps_the_team_of_that_moment(anna, customer):
    team = anna.membership.team
    [entry] = write_log(anna, [customer], CHANGE, "Blocked customer.")
    anna.membership.delete()
    Team.objects.update(name="Customer care")

    assert export("export_history") == [
        {
            "id": entry.pk,
            "time": entry.action_time.isoformat(),
            "user_id": anna.pk,
            "user": "anna@example.com",
            "team_id": team.pk,
            "team": "Support",
            "action": "change",
            "object_type": "accounts.user",
            "object_id": str(customer.pk),
            "object": "customer@example.com",
            "message": "Blocked customer.",
        }
    ]


def test_old_records_and_views_of_a_list(anna, customer):
    LogEntry.objects.log_actions(anna.pk, [customer], CHANGE, "Before the rollout.")
    write_list_view(anna, User)

    old, view = export("export_history")

    assert (old["team_id"], old["team"], old["message"]) == (None, "", "Before the rollout.")
    assert (view["team"], view["action"]) == ("Support", "view")
    assert (view["object_id"], view["object"]) == (None, "users")


def test_period_includes_the_first_and_the_last_day(anna, customer):
    for moment in ("01-31T23:59:59", "02-01T00:00:00", "02-28T23:59:59", "03-01T00:00:00"):
        [entry] = write_log(anna, [customer], CHANGE, moment)
        LogEntry.objects.filter(pk=entry.pk).update(action_time=f"2026-{moment}Z")

    def get_moments(*period):
        return [record["message"] for record in export("export_history", *period)]

    assert get_moments("--from", "2026-02-01", "--to", "2026-02-28") == ["02-01T00:00:00", "02-28T23:59:59"]
    assert get_moments("--from", "2026-03-01") == ["03-01T00:00:00"]
    assert get_moments("--to", "2026-01-31") == ["01-31T23:59:59"]


def test_activity_of_one_person_and_history_of_one_object(anna):
    boris = make_staff("boris", "Billing")
    customer = User.objects.create_user("customer@example.com", pk=1000)
    team = Team.objects.create(name="Same number", pk=1000)
    write_log(anna, [customer, team, boris], CHANGE)
    write_log(boris, [customer], CHANGE)
    customer.delete()

    activity = export("export_staff_activity", "anna@example.com")
    history = export("export_object_history", "accounts.user", "1000")

    assert [record["object"] for record in activity] == [customer.email, "Same number", boris.email]
    assert [(record["user"], record["object"]) for record in history] == [
        (anna.email, customer.email),
        (boris.email, customer.email),
    ]


def test_empty_export_is_still_a_valid_file():
    assert export("export_history") == []
    assert run("export_history").startswith("id,time,user_id,user,team_id,team,")


def test_formula_is_not_run_by_a_spreadsheet(anna):
    write_log(anna, [User.objects.create_user("=1+1@example.com", "secret")], CHANGE)

    assert ",'=1+1@example.com," in run("export_history")
    assert '"=1+1@example.com"' in run("export_history", "--format", "json")


def test_export_does_not_make_a_query_per_record(anna, customer, django_assert_num_queries):
    LogEntry.objects.log_actions(anna.pk, [customer], CHANGE, "Before the rollout.")
    write_log(anna, [customer] * 5, CHANGE)

    with django_assert_num_queries(3):  # one for the records, two for the transaction
        run("export_history")


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        (["export_staff_activity", "nobody@example.com"], "There is no user nobody@example.com."),
        (["export_object_history", "accounts.usr", "1"], "There is no model accounts.usr."),
        (["export_object_history", "user", "1"], "There is no model user."),
        (["export_history", "--from", "yesterday"], "invalid day value: 'yesterday'"),
        (["export_history", "--from", "2026-02-02", "--to", "2026-02-01"], "The period ends before"),
    ],
)
def test_mistake_in_arguments_is_explained(arguments, message):
    with pytest.raises(CommandError, match=message):
        run(*arguments)
