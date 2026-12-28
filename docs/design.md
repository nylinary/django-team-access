# Team-based access: design

Superusers link permission groups to teams once. After that, team leads decide who gets those permissions by adding
people to their team. A3 means entry 3 in [assumptions and questions](assumptions-and-questions.md).

## 1. What is built and how it behaves

**Teams.** Superusers create teams, link groups to them, add people and mark leads. A staff user is in at most one team,
and the database enforces it. A lead opens only their own team, adds active staff users who have no team, and removes
ordinary members. They cannot remove a lead or change anything else about the team (A6, A7).

**Permissions.** A staff user has the permissions of the groups of their active team and no others. Groups assigned to
the person directly are ignored and no longer shown. Superusers can do everything. Nothing is copied, so moving a
person, changing the groups of a team or deactivating it takes effect on the next request. Access checks take two
queries per request, as many as before.

**History.** Every change and every opened list, record or history writes a `LogEntry` (A2). The author's team is saved
with it as a link and as text. The history page shows `email [team]`, and the label stays true when the person moves or
the team is renamed. Joining and leaving a team is also kept in its own table, where rows are only added, and is shown
on the staff profile. Three commands export the log as CSV or JSON.

**Errors in access.** Every refusal is written to stderr with the person, their team and the URL, and so is every
failure to calculate permissions (A15). A bulk action without permission, which Django silently ignores, is refused too.

### Where it steps away from Django's defaults

| Django | Here | Why |
|---|---|---|
| `ModelBackend` takes permissions from the user's own groups | `TeamBackend` takes them from the team and inherits the rest | One source of truth. Copying a team's groups to its members needs a sync after every change, and a missed one is an access error that nobody sees |
| A model permission decides who manages teams | The lead mark does | A model permission cannot say "only your own team" |
| `change_user` edits anyone, `change_group` any group | Only superusers edit staff accounts and groups (A3) | Either one is enough to give yourself any permission |
| The log records only changes and has no team | Views are recorded too, and the team is in a separate table, one row per entry | Stories 6 and 9. `LogEntry` belongs to Django, so adding a field to it means changing Django's own migrations |
| Deleting a user deletes their log entries | Staff users with history are deactivated, not deleted (A11) | The history must stay truthful |

## 2. Switching real users over

Direct groups stay in the database until the last step. The `TEAM_PERMISSIONS` setting chooses where permissions come
from, direct groups or the team, so both the switch and the way back are just a restart. It also shows or hides the
groups on the user page. Everything else, such as teams, the history and the exports, works the same either way.

1. **Before the release,** find staff who have `change_user` or `change_group` (`ModelBackend().with_perm()` lists them)
   and agree on each case, because the release narrows both (A3). Also find code that reads `user.groups` instead of
   checking permissions: it would not notice teams.
2. **Release with the setting off.** Permissions still come from direct groups. The migrations only add tables and
   indexes, and the indexes are built without blocking writes. Everyone has to sign in once more, because a session
   remembers the old backend. If the release itself fails, the old code can run on the new database.
3. **Make the list.** `report_access` prints the groups and permissions of every active staff user as CSV. The business
   adds the team and the lead mark (A4). Superusers create the teams and link the groups.
4. **Check the list.** `assign_teams list.csv` puts people into teams inside a transaction, compares permissions before
   and after for all staff, not only those on the list, and rolls back. It prints everyone who would lose or get
   something. Each difference is either fixed or marked as approved in the list.
5. **Save it** with `--apply`: all or nothing. Permissions still come from direct groups.
6. **Switch on.** Repeat the check, because groups and teams may have changed since. Then set `TEAM_PERMISSIONS=True`
   and restart. Permissions are the same on both sides, so the servers can restart one by one. Watch stderr for
   refusals.
7. **Way back:** set it to `False` and restart. This is for the first days, because later changes made by leads are not
   copied to the direct groups.
8. **Clean up** after a few quiet weeks: delete the direct groups and permissions, then the setting.

This was rehearsed on the demo data, from the `baseline` tag to the switch and back. Only one ability was lost, and it
is the case from step 1: the editor, who has `change_user`, can no longer edit staff accounts.

## 3. What could go wrong

| Risk | What protects from it | What remains |
|---|---|---|
| **Losing access:** a person is not on the list, or something changed after it was made | The check covers all staff and is repeated right before the switch | Changes in the minutes between the check and the restart. Someone who is inactive now has no team when they return, until a lead adds them |
| **Losing access:** a lead removes the wrong person, or a team is deactivated by mistake | It is easy to undo, and the history shows who did it | The person cannot work until someone notices |
| **Extra access:** people with different permissions end up in one team | The check prints who would get what (A5) | The business has to choose: another team, or the same permissions for all |
| **Extra access:** a lead adds the wrong person, or a superuser links the wrong group | Leads choose only from staff without a team, only superusers link groups, and the history shows both | Nobody approves it first, and a group affects the whole team |
| **Extra access:** the setting is lost, and the direct groups work again | They are deleted after a few weeks (step 8) | Until then, one lost variable brings everyone's old permissions back |
| **Wrong history:** a new admin page does not write the log | A test fails if a page is registered without logging | Changes made in the shell or in SQL are not recorded |
| **Slow pages:** views make the log grow fast | Indexes: with 3 million entries a customer's history opens in 4 ms instead of 156 | Nothing deletes old entries (A18) |
| **The log cannot be written** | The action is rolled back, so nothing happens without a record | A broken log stops work in the admin |
