import pytest


@pytest.fixture(autouse=True)
def after_the_rollout(settings):
    """Tests describe the system with teams switched on, whatever .env says."""
    settings.TEAM_PERMISSIONS = True
