# Team-based access for a Django back-office

Team leads, not superusers, decide who can do what in the support back-office. Superusers link permission groups to
teams, leads add people to their team, and people get the permissions of that team.

- [Design](docs/design.md): how it behaves, how to switch real users over, what could go wrong.
- [Assumptions and questions](docs/assumptions-and-questions.md) for the product owner.

The tag `baseline` is the system before the change, where groups are assigned to people directly. The commits after it
are the solution, in the order in which it would be released.

## Run the project

You need Docker and [uv](https://docs.astral.sh/uv/). uv installs Python and the packages by itself.

```bash
docker compose up -d --wait
cp .env.example .env
uv run python manage.py migrate
uv run python manage.py seed_demo
uv run python manage.py assign_teams demo/teams.csv --apply
uv run python manage.py createsuperuser
uv run python manage.py runserver
```

`seed_demo` creates customers, staff, groups and empty teams. `assign_teams` puts the staff into the teams. If port 5433
is taken, change it in `docker-compose.yml` and `.env.example` first.

Open http://127.0.0.1:8000/admin/. The password of all demo staff is `demo`.

| Sign in as | Team | What they can do |
|---|---|---|
| `support1@example.com` | Support | Block and unblock customers |
| `support2@example.com` | Support, lead | The same, and manage the members of Support |
| `direct@example.com` | Senior support | Block, unblock and export customers |
| `senior@example.com` | Senior support, lead | The same, and manage the members of Senior support |
| `editor@example.com` | Profile editors, lead | Edit customers, and manage the members of Profile editors |
| `newcomer@example.com` | None | Nothing, until a lead adds them to a team |

For example, sign in as `support2` and add `newcomer` to the team. Then sign in as `newcomer`, block a customer and open
the history of that customer: the team is next to the email. The profile of `newcomer` shows when they joined the team.

## Run the tests

```bash
uv run pytest
uv run ruff check .
```

The tests need the database from `docker compose`. They create a separate one inside it.

## Try the switch-over

1. Delete the database with `docker compose down -v`, then run the commands above up to and including `seed_demo`.
2. Set `TEAM_PERMISSIONS=False` in `.env` and start the server. Staff have the groups assigned to them directly, as they
   do today.
3. `uv run python manage.py report_access` prints what everyone can do. This is the template for the list of teams.
4. `uv run python manage.py assign_teams demo/teams.csv` checks the list, and `--apply` saves it. Delete somebody's row
   from the file to see how the check refuses.
5. Set `TEAM_PERMISSIONS=True` and restart the server. Everyone can do the same as before.

The code itself has the setting off by default, so after a release permissions still come from direct groups.

## Export the history

```bash
uv run python manage.py export_staff_activity support1@example.com
uv run python manage.py export_object_history accounts.user 10 --format json
uv run python manage.py export_history --from 2026-12-01 --to 2026-12-31 > history.csv
```

Every command accepts `--from` and `--to` (whole days in UTC, both included) and `--format` (`csv` or `json`).

## Where to look

| Story | Code |
|---|---|
| 1–4. Teams, members and leads | [models](teams/models.py), [admin](teams/admin.py), [services](teams/services.py) |
| 5, 7. Permissions from an active team | [backend](teams/backends.py), [user admin](accounts/admin.py) |
| 6, 9. Reads and writes in the history, with the team | [audit](teams/audit.py) |
| 8. Switching real users over | [rollout](teams/rollout.py), [assign_teams](teams/management/commands/assign_teams.py) |
| 10. Team history on the staff profile | `MembershipEventInline` in [admin](teams/admin.py) |
| 11. Export commands | [exports](teams/exports.py) |
| Errors in access in stderr | [middleware](teams/middleware.py), [backend](teams/backends.py) |

## Left out on purpose

- **A page of the team for ordinary members** and **an HR interface for new staff accounts.** Both wait for an answer
  from the product owner (entries 17 and 8).
- **Personal permissions on top of a team.** They would bring back what story 5 removes (entry 5).
- **Deleting the direct groups and the setting.** This belongs to a later release, when the switch has proved itself.
- **A page with the whole log in the admin.** The export commands cover it for now.
- **Deleting old log entries.** How long to keep them is a question (entry 18).
- **Very large bulk actions.** An action loads all selected customers into memory and writes one entry for each. 10,000
  customers take about a second, 100,000 about eight. Millions need batches in the background.
- **Fast search by a part of an email or a name.** It reads the whole table, as it did before: 0.4 seconds for 3 million
  users. A trigram index would help.
- **`TeamBackend.with_perm()`.** Django's method that lists everyone with a permission still looks at direct groups.
  Nothing in the project uses it.
- **Production setup:** CI, static files and deployment.
