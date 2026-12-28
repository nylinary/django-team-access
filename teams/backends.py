import logging

from django.conf import settings
from django.contrib.auth.backends import ModelBackend
from django.contrib.auth.models import Permission

logger = logging.getLogger(__name__)


def get_team_permissions(user):
    return Permission.objects.filter(group__teams__is_active=True, group__teams__memberships__user=user)


class TeamBackend(ModelBackend):
    """Permissions come only from the groups of the user's active team, not from the user's own groups.

    Django still does the rest: it caches them for one request, gives nothing to inactive users and everything
    to superusers. While TEAM_PERMISSIONS is off, permissions work as they did before teams.
    """

    def get_all_permissions(self, user_obj, obj=None):
        try:
            return super().get_all_permissions(user_obj, obj)
        except Exception:
            logger.exception("Could not get the permissions of %s", user_obj)
            raise  # an error page is better than wrong access

    def _get_group_permissions(self, user_obj):
        if settings.TEAM_PERMISSIONS:
            return get_team_permissions(user_obj)
        return super()._get_group_permissions(user_obj)

    def _get_user_permissions(self, user_obj):
        if settings.TEAM_PERMISSIONS:
            return Permission.objects.none()
        return super()._get_user_permissions(user_obj)
