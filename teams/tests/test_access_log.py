import pytest
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import PermissionDenied

from accounts.models import User
from teams import backends
from teams.middleware import AccessLogMiddleware
from teams.models import Membership, Team

pytestmark = pytest.mark.django_db


@pytest.fixture
def lead(client):
    user = User.objects.create_user("lead@example.com", "secret", is_staff=True)
    Membership.objects.create(user=user, team=Team.objects.create(name="Support"), is_lead=True)
    client.force_login(user)
    return user


def test_only_refusals_are_logged(client, caplog, lead):
    own_page = f"/admin/teams/team/{lead.membership.team_id}/change/"
    other_page = f"/admin/teams/team/{Team.objects.create(name='Billing').pk}/change/"

    assert client.get(own_page).status_code == 200
    assert "Access denied" not in caplog.text

    assert client.get(other_page).status_code == 403
    assert f"Access denied: lead@example.com [Support] GET {other_page}" in caplog.text


def test_refusal_of_a_visitor_is_logged(rf, caplog):
    request = rf.get("/private/")
    request.user = AnonymousUser()

    AccessLogMiddleware(get_response=None).process_exception(request, PermissionDenied())

    assert "Access denied: AnonymousUser [no team] GET /private/" in caplog.text


def test_failure_to_get_permissions_is_logged(client, caplog, monkeypatch, lead):
    def fail(user):
        raise RuntimeError("the database is down")

    monkeypatch.setattr(backends, "get_team_permissions", fail)

    with pytest.raises(RuntimeError):
        client.get("/admin/")
    assert "Could not get the permissions of lead@example.com" in caplog.text
