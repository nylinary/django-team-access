"""Moving staff from direct groups to teams. Not needed once the rollout is over."""

from django.contrib.auth.backends import ModelBackend

from accounts.models import User
from teams.backends import get_team_permissions


def get_staff():
    """Everyone whose access depends on groups: superusers can do everything, inactive users nothing."""
    return User.objects.filter(is_staff=True, is_active=True, is_superuser=False).order_by("email")


def get_direct_permissions(user):
    """What the user has without teams, whatever TEAM_PERMISSIONS says."""
    return ModelBackend().get_all_permissions(user)


def describe_difference(user):
    """What the user would lose and get if permissions came from the team. Empty if nothing changes."""
    before = get_direct_permissions(user)
    team = get_team_permissions(user).values_list("content_type__app_label", "codename")
    after = {f"{app}.{codename}" for app, codename in team}
    changes = {"loses": before - after, "gets": after - before}
    return "; ".join(f"{verb} {', '.join(sorted(names))}" for verb, names in changes.items() if names)
