"""Joining and leaving a team. Every change is also written to the history."""

from django.db import transaction

from teams.models import Membership, MembershipEvent


@transaction.atomic
def add_member(membership, actor):
    membership.save()
    write_event(membership, MembershipEvent.Action.ADDED, actor)


@transaction.atomic
def remove_member(membership, actor):
    write_event(membership, MembershipEvent.Action.REMOVED, actor)
    membership.delete()


def write_event(membership, action, actor):
    MembershipEvent.objects.create(
        user=membership.user,
        team=membership.team,
        team_name=membership.team.name,
        action=action,
        actor=actor,
    )


def get_led_team_id(user):
    """The active team this user leads. Cached on the user for one request, as Django caches permissions."""
    if user.is_anonymous:  # the login page checks permissions before anyone signs in
        return None
    if not hasattr(user, "_led_team_id"):
        led = Membership.objects.filter(user=user, is_lead=True, team__is_active=True)
        user._led_team_id = led.values_list("team_id", flat=True).first()
    return user._led_team_id


def can_manage_team(user, team=None):
    """Superusers manage every team, a lead only their own. Without `team`: can they manage any at all?"""
    if user.is_superuser:
        return True
    led_team_id = get_led_team_id(user)
    return led_team_id is not None and (team is None or team.pk == led_team_id)
