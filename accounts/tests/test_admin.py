import pytest
from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.auth.models import Group, Permission

from accounts.models import User
from teams.models import Membership, Team

pytestmark = pytest.mark.django_db

USERS_URL = "/admin/accounts/user/"


def make_staff(*codenames, email="staff@example.com"):
    """Has the same permissions before the switch (own group) and after it (group of the team)."""
    group = Group.objects.create(name=f"Group of {email}")
    group.permissions.set(Permission.objects.filter(codename__in=codenames))
    team = Team.objects.create(name=f"Team of {email}")
    team.groups.add(group)
    staff = User.objects.create_user(email, "secret", is_staff=True)
    staff.groups.add(group)
    Membership.objects.create(user=staff, team=team)
    return staff


def card(user, page="change"):
    return f"{USERS_URL}{user.pk}/{page}/"


def run_action(client, action, user):
    return client.post(USERS_URL, {"action": action, "_selected_action": [user.pk]})


@pytest.fixture
def customer():
    return User.objects.create_user("customer@example.com", "secret")


def test_staff_with_permission_blocks_customer(client, customer):
    staff = make_staff("view_user", "block_user")
    client.force_login(staff)

    run_action(client, "block_customers", customer)

    customer.refresh_from_db()
    entry = LogEntry.objects.get()
    assert customer.is_blocked
    assert (entry.user, entry.object_id) == (staff, str(customer.pk))
    assert entry.change_message == "Blocked customer."


def test_staff_without_permission_cannot_block(client, customer, caplog):
    client.force_login(make_staff("view_user"))

    assert run_action(client, "block_customers", customer).status_code == 403

    customer.refresh_from_db()
    assert not customer.is_blocked
    assert not LogEntry.objects.exists()
    assert "Access denied: staff@example.com [Team of staff@example.com] POST" in caplog.text
    assert "action 'block_customers'" in caplog.text


def test_block_skips_staff(client):
    client.force_login(make_staff("view_user", "block_user"))
    colleague = make_staff(email="colleague@example.com")

    run_action(client, "block_customers", colleague)

    colleague.refresh_from_db()
    assert not colleague.is_blocked


def test_export_returns_customer_data_and_is_logged(client, customer):
    client.force_login(make_staff("view_user", "export_user"))

    response = run_action(client, "export_customers", customer)

    assert [row["email"] for row in response.json()] == ["customer@example.com"]
    assert LogEntry.objects.get().change_message == "Exported customer data."


@pytest.mark.parametrize("team_permissions", [False, True])
def test_editor_changes_a_customer_but_not_their_access(client, customer, settings, team_permissions):
    settings.TEAM_PERMISSIONS = team_permissions
    editor = make_staff("view_user", "change_user")
    client.force_login(editor)

    profile = {"email": customer.email, "name": "New name", "is_active": "on"}
    access = {"is_staff": "on", "is_superuser": "on", "groups": [editor.groups.get().pk]}
    client.post(card(customer), profile | access)

    customer.refresh_from_db()
    assert customer.name == "New name"
    assert not (customer.is_staff or customer.is_superuser or customer.groups.exists())
    assert "Reset password" in client.get(card(customer)).content.decode()
    assert client.get(card(customer, "password")).status_code == 200


def test_editor_cannot_change_staff_or_superusers(client):
    editor = make_staff("view_user", "change_user", "delete_user")
    colleague = make_staff(email="colleague@example.com")
    root = User.objects.create_user("root@example.com", "secret", is_superuser=True)
    client.force_login(editor)

    for account in (editor, colleague, root):
        urls = [card(account, page) for page in ("change", "password", "delete")]
        assert [client.post(url, {"post": "yes"}).status_code for url in urls] == [403, 403, 403], account
        page = client.get(card(account))
        assert page.status_code == 200
        assert "Reset password" not in page.content.decode()


@pytest.mark.parametrize("team_permissions", [False, True])
def test_groups_are_assigned_directly_only_before_the_switch(client, settings, team_permissions):
    settings.TEAM_PERMISSIONS = team_permissions
    staff, group = make_staff(), Group.objects.create(name="Data export")
    client.force_login(User.objects.create_superuser("root@example.com", "secret"))

    page = client.get(card(staff)).content.decode()
    history = {"membership_events-TOTAL_FORMS": 0, "membership_events-INITIAL_FORMS": 0}
    client.post(card(staff), {"email": staff.email, "is_staff": "on", "groups": [group.pk], **history})

    assert ('name="groups"' in page) is not team_permissions
    assert staff.groups.contains(group) is not team_permissions


def test_superuser_turns_a_customer_into_a_staff_user(client, customer):
    client.force_login(User.objects.create_superuser("root@example.com", "secret"))

    client.post(card(customer), {"email": customer.email, "is_active": "on", "is_staff": "on"})

    customer.refresh_from_db()
    assert customer.is_staff


def test_author_of_log_entries_cannot_be_deleted(client, customer):
    author = make_staff(email="author@example.com")
    LogEntry.objects.log_actions(author.pk, [customer], CHANGE, "Before the rollout.")
    client.force_login(User.objects.create_superuser("root@example.com", "secret"))

    assert client.post(card(author, "delete"), {"post": "yes"}).status_code == 403
    client.post(USERS_URL, {"action": "delete_selected", "_selected_action": [author.pk], "post": "yes"})
    assert LogEntry.objects.filter(user=author).exists()

    assert client.post(card(customer, "delete"), {"post": "yes"}).status_code == 302
    assert not User.objects.filter(pk=customer.pk).exists()
