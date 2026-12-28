import pytest
from django.core.management import call_command

from accounts.models import User


@pytest.mark.django_db
def test_seed_demo_can_run_twice(settings):
    settings.TEAM_PERMISSIONS = False  # the demo data is the system before teams
    call_command("seed_demo")
    call_command("seed_demo")

    assert User.objects.filter(is_staff=True).count() == 7
    assert User.objects.get(email="senior@example.com").has_perm("accounts.export_user")
