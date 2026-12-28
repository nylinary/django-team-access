import csv
import re
from io import StringIO

import pytest
from django.conf import settings
from django.core.management import CommandError, call_command

from accounts.models import User
from teams.models import Membership, MembershipEvent, Team

pytestmark = pytest.mark.django_db

DEMO_LIST = settings.BASE_DIR / "demo" / "teams.csv"


@pytest.fixture(autouse=True)
def demo_data():
    call_command("seed_demo")


@pytest.fixture
def change_list(tmp_path):
    """The demo list with changes in the row of one person."""

    def change(name, changes):
        with DEMO_LIST.open() as file:
            rows = [
                row | changes if row["email"] == f"{name}@example.com" else row
                for row in csv.DictReader(file)
            ]
        path = tmp_path / "teams.csv"
        with path.open("w", newline="") as file:
            table = csv.DictWriter(file, rows[0])
            table.writeheader()
            table.writerows(rows)
        return path

    return change


def get_access():
    return {user.email: user.get_all_permissions() for user in User.objects.filter(is_staff=True)}


def test_nobody_loses_or_gets_access(settings):
    settings.TEAM_PERMISSIONS = False
    before = get_access()

    call_command("assign_teams", DEMO_LIST, "--apply")
    settings.TEAM_PERMISSIONS = True

    assert get_access() == before
    assert before["senior@example.com"] > before["support1@example.com"] > before["newcomer@example.com"]
    assert Membership.objects.get(user__email="support2@example.com").is_lead
    assert set(MembershipEvent.objects.values_list("action", "actor")) == {("added", None)}


def test_check_saves_nothing():
    call_command("assign_teams", DEMO_LIST)

    assert not Membership.objects.exists()
    assert not MembershipEvent.objects.exists()


@pytest.mark.parametrize(
    ("name", "changes", "problem"),
    [
        ("senior", {"team": "Support"}, "senior@example.com (Support): loses accounts.export_user"),
        ("newcomer", {"team": "Support"}, "newcomer@example.com (Support): gets accounts.block_user"),
        ("editor", {"team": ""}, "editor@example.com (no team): loses accounts.change_user"),
        ("editor", {"team": "Editors"}, "editor@example.com: there is no active team Editors"),
        ("editor", {"lead": "+"}, "editor@example.com: lead and approved must be yes or empty"),
        ("newcomer", {"email": "customer1@example.com"}, "customer1@example.com: is not a staff user"),
    ],
)
def test_nothing_is_saved_while_there_is_a_problem(change_list, name, changes, problem):
    with pytest.raises(CommandError, match=re.escape(problem)):
        call_command("assign_teams", change_list(name, changes), "--apply")

    assert not Membership.objects.exists()


def test_inactive_team_and_another_team_are_problems():
    Team.objects.filter(name="Profile editors").update(is_active=False)
    Membership.objects.create(
        user=User.objects.get(email="support1@example.com"), team=Team.objects.get(name="Senior support")
    )

    with pytest.raises(CommandError) as error:
        call_command("assign_teams", DEMO_LIST, "--apply")

    assert "editor@example.com: there is no active team Profile editors" in str(error.value)
    assert "support1@example.com: is already a member of Senior support" in str(error.value)


def test_approved_difference_is_not_a_problem(change_list):
    path = change_list("newcomer", {"team": "Support", "approved": "yes"})

    call_command("assign_teams", path, "--apply")

    assert User.objects.get(email="newcomer@example.com").has_perm("accounts.block_user")


def test_report_is_a_template_for_the_list(tmp_path):
    report = StringIO()
    call_command("report_access", stdout=report)

    rows = {row["email"]: row for row in csv.DictReader(StringIO(report.getvalue()))}
    assert "inactive@example.com" not in rows
    assert rows["direct@example.com"]["groups"] == "Support"
    assert "accounts.export_user" in rows["direct@example.com"]["permissions"]

    path = tmp_path / "report.csv"
    path.write_text(report.getvalue())
    with pytest.raises(CommandError, match=re.escape("support1@example.com (no team): loses")):
        call_command("assign_teams", path)
