import logging

from django.core.exceptions import PermissionDenied

from teams.audit import get_team

logger = logging.getLogger(__name__)


class AccessLogMiddleware:
    """Writes every refusal to stderr: who it was, from which team, and what they tried to do."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_exception(self, request, exception):
        if isinstance(exception, PermissionDenied):
            team = get_team(request.user) if request.user.is_authenticated else None
            logger.warning(
                "Access denied: %s [%s] %s %s %s",
                request.user,
                team or "no team",
                request.method,
                request.get_full_path(),
                exception,
            )
