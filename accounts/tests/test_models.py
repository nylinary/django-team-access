import pytest

from accounts.models import User


@pytest.mark.django_db
def test_new_user_is_a_customer_by_default():
    user = User.objects.create_user("customer@example.com", "secret")

    assert user.check_password("secret")
    assert not user.is_staff
    assert not user.is_superuser


@pytest.mark.django_db
def test_superuser_can_open_admin(client):
    client.force_login(User.objects.create_superuser("root@example.com", "secret"))

    assert client.get("/admin/").status_code == 200
