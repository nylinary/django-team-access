import pytest


@pytest.fixture(autouse=True)
def after_the_rollout(settings):
    """Tests describe the system with teams switched on, whatever .env says."""
    settings.TEAM_PERMISSIONS = True


@pytest.fixture(autouse=True)
def fast_passwords(settings):
    """The default hasher is slow on purpose, and it took most of the time of the test run."""
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
