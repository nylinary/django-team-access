import pytest
from django.contrib import admin
from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.auth.models import Group, Permission
from django.db import connection
from django.db.models import ProtectedError
from django.test.utils import CaptureQueriesContext

from accounts.models import User
from teams import audit
from teams.models import LogEntryTeam, Membership, Team

pytestmark = pytest.mark.django_db

LIST = "/admin/accounts/user/"


@pytest.fixture
def staff(client):
    """A signed in staff user from the Support team."""
    group = Group.objects.create(name="Support group")
    group.permissions.set(Permission.objects.filter(codename__in=["view_user", "change_user", "block_user"]))
    team = Team.objects.create(name="Support")
    team.groups.add(group)
    user = User.objects.create_user("staff@example.com", "secret", is_staff=True)
    user.groups.add(group)
    Membership.objects.create(user=user, team=team)
    client.force_login(user)
    return user


@pytest.fixture
def customers():
    return [User.objects.create_user(f"customer{number}@example.com", "secret") for number in range(2)]


def block(client, users):
    client.post(LIST, {"action": "block_customers", "_selected_action": [user.pk for user in users]})


def test_history_keeps_the_team_after_a_move_and_a_rename(client, staff, customers):
    billing = Team.objects.create(name="Billing")
    billing.groups.set(staff.groups.all())
    card = f"{LIST}{customers[0].pk}"
    LogEntry.objects.log_actions(staff.pk, customers[:1], CHANGE, "Before the rollout.")
    block(client, customers[:1])
    Team.objects.filter(name="Support").update(name="Customer care")
    Membership.objects.filter(user=staff).update(team=billing)
    client.post(f"{card}/change/", {"email": customers[0].email, "name": "New name", "is_active": "on"})

    page = client.get(f"{card}/history/").content.decode()

    assert page.count("<td>staff@example.com</td>") == 1
    assert page.count("<td>staff@example.com [Support]</td>") == 1
    assert page.count("<td>staff@example.com [Billing]</td>") == 1
    assert "Customer care" not in page


def test_bulk_action_labels_every_record(client, staff, customers):
    block(client, customers)

    assert list(LogEntryTeam.objects.values_list("team_name", flat=True)) == ["Support", "Support"]


@pytest.mark.parametrize(
    ("path", "message"),
    [("", "Viewed the list."), ("{pk}/change/", "Viewed."), ("{pk}/history/", "Viewed the history.")],
)
def test_opening_a_page_is_logged_once(client, staff, customers, path, message):
    client.get(LIST + path.format(pk=customers[0].pk))

    entry = LogEntry.objects.get()
    assert (entry.user, entry.action_flag, entry.change_message) == (staff, audit.VIEW, message)
    assert entry.object_id == (str(customers[0].pk) if path else None)
    assert entry.team_label.team_name == "Support"


def test_nothing_happens_if_the_log_cannot_be_written(client, staff, customers, monkeypatch):
    def fail(user, entries):
        raise RuntimeError("no log")

    monkeypatch.setattr(audit, "save_team", fail)

    with pytest.raises(RuntimeError):
        client.get(f"{LIST}{customers[0].pk}/change/")
    with pytest.raises(RuntimeError):
        block(client, customers)

    customers[0].refresh_from_db()
    assert not customers[0].is_blocked
    assert not LogEntry.objects.exists()


def test_history_does_not_make_a_query_per_row(client, staff, customers):
    def count_queries():
        with CaptureQueriesContext(connection) as queries:
            client.get(f"{LIST}{customers[0].pk}/history/")
        return len(queries)

    block(client, customers[:1])
    few = count_queries()
    for _ in range(10):
        block(client, customers[:1])

    assert count_queries() == few


def test_staff_user_with_log_entries_cannot_be_deleted(client, staff, customers):
    block(client, customers)

    with pytest.raises(ProtectedError):
        staff.delete()


def test_every_registered_admin_writes_the_log():
    assert all(isinstance(item, audit.LoggedAdminMixin) for item in admin.site._registry.values())
