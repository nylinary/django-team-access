import pytest
from django.contrib.admin.models import LogEntry
from django.contrib.auth.models import Group, Permission

from accounts.models import User

pytestmark = pytest.mark.django_db

USERS_URL = "/admin/accounts/user/"


def make_staff(*codenames, email="staff@example.com"):
    group = Group.objects.create(name=f"Group of {email}")
    group.permissions.set(Permission.objects.filter(codename__in=codenames))
    staff = User.objects.create_user(email, "secret", is_staff=True)
    staff.groups.add(group)
    return staff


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


def test_staff_without_permission_cannot_block(client, customer):
    client.force_login(make_staff("view_user"))

    run_action(client, "block_customers", customer)

    customer.refresh_from_db()
    assert not customer.is_blocked
    assert not LogEntry.objects.exists()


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
