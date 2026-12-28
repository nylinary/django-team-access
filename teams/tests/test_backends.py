import pytest
from django.contrib.auth.models import Group, Permission

from accounts.models import User
from teams.models import Membership, Team

pytestmark = pytest.mark.django_db


def make_group(codename):
    group = Group.objects.create(name=codename)
    group.permissions.add(Permission.objects.get(codename=codename))
    return group


def permissions_of(user):
    """What the next request will see. Django caches permissions on the user object, so load a new one."""
    return User.objects.get(pk=user.pk).get_all_permissions()


@pytest.fixture
def team():
    team = Team.objects.create(name="Support")
    team.groups.add(make_group("block_user"))
    return team


@pytest.fixture
def anna(team):
    """A member of Support who also has a group and a permission assigned directly."""
    user = User.objects.create_user("anna@example.com", "secret", is_staff=True)
    user.groups.add(make_group("export_user"))
    user.user_permissions.add(Permission.objects.get(codename="change_user"))
    Membership.objects.create(user=user, team=team)
    return user


def test_permissions_come_only_from_the_team(anna):
    assert permissions_of(anna) == {"accounts.block_user"}


def test_nothing_changes_before_the_switch(anna, settings):
    settings.TEAM_PERMISSIONS = False

    assert permissions_of(anna) == {"accounts.export_user", "accounts.change_user"}


def test_permissions_follow_the_team_at_once(anna, team):
    team.groups.add(make_group("unblock_user"))
    assert permissions_of(anna) == {"accounts.block_user", "accounts.unblock_user"}

    Team.objects.update(is_active=False)
    assert permissions_of(anna) == set()

    Team.objects.update(is_active=True)
    assert permissions_of(anna) == {"accounts.block_user", "accounts.unblock_user"}

    anna.membership.delete()
    assert permissions_of(anna) == set()


def test_superuser_needs_no_team():
    root = User.objects.create_superuser("root@example.com", "secret")

    assert root.has_perm("accounts.export_user")


def test_one_query_for_all_checks_of_a_request(anna, django_assert_num_queries):
    user = User.objects.get(pk=anna.pk)

    with django_assert_num_queries(1):
        assert user.has_perm("accounts.block_user")
        assert not user.has_perm("accounts.export_user")
        assert user.has_module_perms("accounts")
