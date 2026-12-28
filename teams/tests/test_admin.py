import re

import pytest
from django.contrib.auth.models import Group, Permission
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils.html import strip_tags

from accounts.models import User
from teams.models import Membership, MembershipEvent, Team

pytestmark = pytest.mark.django_db

TEAMS = "/admin/teams/team/"


def make_staff(name, team=None, is_lead=False):
    user = User.objects.create_user(f"{name}@example.com", "secret", is_staff=True)
    if team:
        Membership.objects.create(user=user, team=team, is_lead=is_lead)
    return user


def save_team(client, team, add=(), remove=(), **fields):
    """Submit the team page the way the browser does it."""
    data = {"memberships-TOTAL_FORMS": len(add) + len(remove), "memberships-INITIAL_FORMS": len(remove)}
    for index, membership in enumerate(remove):
        data |= {f"memberships-{index}-id": membership.pk, f"memberships-{index}-DELETE": "on"}
    for index, user in enumerate(add, start=len(remove)):
        data[f"memberships-{index}-user"] = user.pk
    return client.post(f"{TEAMS}{team.pk}/change/", data | fields)


@pytest.fixture
def team():
    return Team.objects.create(name="Support")


@pytest.fixture
def lead(team):
    return make_staff("lead", team, is_lead=True)


@pytest.fixture
def root():
    return User.objects.create_superuser("root@example.com", "secret")


def test_superuser_creates_a_team_with_a_group_and_a_lead(client, root):
    group = Group.objects.create(name="Support group")
    anna = make_staff("anna")
    client.force_login(root)

    client.post(
        f"{TEAMS}add/",
        {
            "name": "Support",
            "description": "First line",
            "is_active": "on",
            "groups": [group.pk],
            "memberships-TOTAL_FORMS": 1,
            "memberships-INITIAL_FORMS": 0,
            "memberships-0-user": anna.pk,
            "memberships-0-is_lead": "on",
        },
    )

    team = Team.objects.get()
    assert (team.name, team.description, list(team.groups.all())) == ("Support", "First line", [group])
    assert (anna.membership.team, anna.membership.is_lead) == (team, True)
    event = MembershipEvent.objects.get()
    assert (event.user, event.team_name, event.action, event.actor) == (anna, "Support", "added", root)


def test_superuser_sets_the_lead_mark_but_cannot_swap_the_person(client, team, root):
    anna, boris = make_staff("anna", team), make_staff("boris")
    client.force_login(root)

    save_team(
        client,
        team,
        name="Support",
        is_active="on",
        **{
            "memberships-TOTAL_FORMS": 1,
            "memberships-INITIAL_FORMS": 1,
            "memberships-0-id": anna.membership.pk,
            "memberships-0-user": boris.pk,
            "memberships-0-is_lead": "on",
        },
    )

    membership = Membership.objects.get()
    assert (membership.user, membership.is_lead) == (anna, True)
    assert not MembershipEvent.objects.exists()


def test_superuser_removes_a_lead(client, team, lead, root):
    client.force_login(root)

    save_team(client, team, remove=[lead.membership], name="Support", is_active="on")

    assert not team.memberships.exists()


def test_lead_signs_in_on_the_login_page(client, team, lead):
    assert client.get("/admin/login/").status_code == 200

    client.post("/admin/login/", {"username": lead.email, "password": "secret"})

    assert client.get(f"{TEAMS}{team.pk}/change/").status_code == 200


def test_lead_adds_and_removes_a_member(client, team, lead):
    anna = make_staff("anna")
    client.force_login(lead)

    save_team(client, team, add=[anna])
    assert Membership.objects.get(user=anna).team == team
    save_team(client, team, remove=[Membership.objects.get(user=anna)])
    assert not Membership.objects.filter(user=anna).exists()

    events = MembershipEvent.objects.filter(user=anna, team=team, actor=lead)
    assert list(events.values_list("action", flat=True)) == ["removed", "added"]


def test_member_has_access_only_while_in_the_team(client, team, lead):
    group = Group.objects.create(name="Support group")
    group.permissions.set(Permission.objects.filter(codename="view_user"))
    team.groups.add(group)
    anna = make_staff("anna")

    def open_users():
        client.force_login(anna)
        return client.get("/admin/accounts/user/").status_code

    assert open_users() == 403
    client.force_login(lead)
    save_team(client, team, add=[anna])
    assert open_users() == 200
    client.force_login(lead)
    save_team(client, team, remove=[Membership.objects.get(user=anna)])
    assert open_users() == 403


def test_lead_adds_only_active_staff_users_without_a_team(client, team, lead):
    customer = User.objects.create_user("customer@example.com", "secret")
    former = User.objects.create_user("former@example.com", "secret", is_staff=True, is_active=False)
    busy = make_staff("busy", Team.objects.create(name="Billing"))
    client.force_login(lead)

    for user in (customer, former, busy):
        save_team(client, team, add=[user])

    assert list(team.memberships.values_list("user", flat=True)) == [lead.pk]


def test_lead_sees_all_members_but_cannot_remove_leads(client, team, lead):
    second, anna = make_staff("second", team, is_lead=True), make_staff("anna", team)
    client.force_login(lead)

    page = client.get(f"{TEAMS}{team.pk}/change/")
    rows = page.context["inline_admin_formsets"][0].formset.initial_forms
    assert [(row.instance.user, "checkbox" in str(row["DELETE"])) for row in rows] == [
        (lead, False),
        (second, False),
        (anna, True),
    ]

    save_team(client, team, remove=[lead.membership, second.membership, anna.membership])
    assert set(team.memberships.values_list("user", flat=True)) == {lead.pk, second.pk}


def test_lead_changes_nothing_but_members(client, team, lead):
    group = Group.objects.create(name="Data export")
    anna = make_staff("anna")
    client.force_login(lead)

    save_team(client, team, add=[anna], name="Mine", groups=[group.pk], **{"memberships-0-is_lead": "on"})

    team.refresh_from_db()
    assert (team.name, team.is_active, team.groups.count()) == ("Support", True, 0)
    assert not Membership.objects.get(user=anna).is_lead


def test_lead_opens_only_their_own_active_team(client, team, lead):
    other = Team.objects.create(name="Billing")
    client.force_login(lead)

    assert client.get(TEAMS).url == f"{TEAMS}{team.pk}/change/"
    assert client.get(f"{TEAMS}{team.pk}/change/").status_code == 200
    assert client.get(f"{TEAMS}{other.pk}/change/").status_code == 403
    assert client.get(f"{TEAMS}add/").status_code == 403

    Team.objects.filter(pk=team.pk).update(is_active=False)
    assert client.get(f"{TEAMS}{team.pk}/change/").status_code == 403


def test_team_permissions_do_not_make_a_member_a_lead(client, team):
    group = Group.objects.create(name="Everything about teams")
    group.permissions.set(Permission.objects.filter(content_type__app_label="teams"))
    team.groups.add(group)
    client.force_login(make_staff("member", team))

    assert client.get(TEAMS).status_code == 403
    assert client.get(f"{TEAMS}{team.pk}/change/").status_code == 403


def test_a_team_cannot_be_deleted_even_by_a_superuser(client, team, root):
    client.force_login(root)

    assert client.post(f"{TEAMS}{team.pk}/delete/", {"post": "yes"}).status_code == 403
    assert Team.objects.exists()


def test_only_superusers_change_groups(client, team, root):
    group = Group.objects.create(name="Group editors")
    group.permissions.set(Permission.objects.filter(content_type__model="group"))
    team.groups.add(group)
    member = make_staff("member", team)
    member.groups.add(group)
    page = f"/admin/auth/group/{group.pk}/"

    client.force_login(member)
    assert client.get(f"{page}change/").status_code == 200
    urls = (f"{page}change/", f"{page}delete/", "/admin/auth/group/add/")
    assert [client.post(url, {"name": "Mine"}).status_code for url in urls] == [403, 403, 403]

    client.force_login(root)
    assert client.post(f"{page}change/", {"name": "Renamed"}).status_code == 302


def test_profile_of_a_staff_user_shows_their_team_history(client, team, lead):
    group = Group.objects.create(name="Support group")
    group.permissions.set(Permission.objects.filter(codename="view_user"))
    team.groups.add(group)
    anna, customer = make_staff("anna"), User.objects.create_user("customer@example.com", "secret")
    client.force_login(lead)

    save_team(client, team, add=[anna])
    Team.objects.filter(pk=team.pk).update(name="Customer care")
    save_team(client, team, remove=[Membership.objects.get(user=anna)])

    page = client.get(f"/admin/accounts/user/{anna.pk}/change/").content.decode()
    removed, added = [
        " ".join(strip_tags(row).split()) for row in re.findall(r'<tr class="form-row.*?</tr>', page, re.S)
    ]
    assert removed.endswith("Removed Customer care lead@example.com")
    assert added.endswith("Added Support (now Customer care) lead@example.com")

    page = client.get(f"/admin/accounts/user/{customer.pk}/change/")
    assert page.status_code == 200
    assert "Team history" not in page.content.decode()


def test_team_history_cannot_be_edited(client, team, root):
    anna = make_staff("anna")
    client.force_login(root)
    save_team(client, team, add=[anna], name="Support", is_active="on")
    before = MembershipEvent.objects.values().get()

    response = client.post(
        f"/admin/accounts/user/{anna.pk}/change/",
        {
            "email": anna.email,
            "name": "Anna",
            "is_staff": "on",
            "membership_events-TOTAL_FORMS": 2,
            "membership_events-INITIAL_FORMS": 1,
            "membership_events-0-id": before["id"],
            "membership_events-0-action": "removed",
            "membership_events-0-DELETE": "on",
            "membership_events-1-team": team.pk,
            "membership_events-1-team_name": "Forged",
            "membership_events-1-action": "added",
        },
    )

    anna.refresh_from_db()
    assert (response.status_code, anna.name) == (302, "Anna")
    assert MembershipEvent.objects.values().get() == before


def test_team_history_does_not_make_a_query_per_row(client, team, root):
    anna = make_staff("anna")
    client.force_login(root)

    def count_queries():
        with CaptureQueriesContext(connection) as queries:
            client.get(f"/admin/accounts/user/{anna.pk}/change/")
        return len(queries)

    def move():
        save_team(client, team, add=[anna], name="Support", is_active="on")
        save_team(client, team, remove=[Membership.objects.get(user=anna)], name="Support", is_active="on")

    move()
    few = count_queries()
    move()
    move()

    assert MembershipEvent.objects.count() == 6
    assert count_queries() == few
