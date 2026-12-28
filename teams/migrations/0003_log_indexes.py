"""Now that views are logged too, the log grows fast. Its model belongs to Django, so the indexes are plain SQL."""

from django.db import migrations


def create_index(name, columns):
    return migrations.RunSQL(
        [
            f"DROP INDEX CONCURRENTLY IF EXISTS {name}",  # what is left if the migration was interrupted
            f"CREATE INDEX CONCURRENTLY {name} ON django_admin_log ({columns})",
        ],
        f"DROP INDEX CONCURRENTLY {name}",
    )


class Migration(migrations.Migration):
    atomic = False  # the indexes are built without blocking the table

    dependencies = [
        ("admin", "0003_logentry_add_action_flag_choices"),
        ("teams", "0002_logentryteam"),
    ]

    operations = [
        create_index("teams_log_by_object", "content_type_id, object_id, action_time"),
        create_index("teams_log_by_user", "user_id, action_time"),
        create_index("teams_log_by_time", "action_time"),
    ]
