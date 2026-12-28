import pytest
from django.db import IntegrityError
from django.db.models import ProtectedError

from accounts.models import User
from teams.models import Membership, MembershipEvent, Team

pytestmark = pytest.mark.django_db


@pytest.fixture
def staff():
    return User.objects.create_user("staff@example.com", "secret", is_staff=True)


@pytest.fixture
def team():
    return Team.objects.create(name="Support")


def test_user_cannot_be_in_two_teams(staff, team):
    other = Team.objects.create(name="Billing")
    Membership.objects.create(user=staff, team=team)

    with pytest.raises(IntegrityError):
        Membership.objects.create(user=staff, team=other)


def test_team_with_members_cannot_be_deleted(staff, team):
    Membership.objects.create(user=staff, team=team)

    with pytest.raises(ProtectedError):
        team.delete()


def test_user_with_team_history_cannot_be_deleted(staff, team):
    MembershipEvent.objects.create(
        user=staff, team=team, team_name=team.name, action=MembershipEvent.Action.ADDED
    )

    with pytest.raises(ProtectedError):
        staff.delete()
