from django.contrib import admin
from django.contrib.auth.admin import GroupAdmin as BaseGroupAdmin
from django.contrib.auth.models import Group

from teams.audit import LoggedAdminMixin

admin.site.unregister(Group)


@admin.register(Group)
class GroupAdmin(LoggedAdminMixin, BaseGroupAdmin):
    pass
