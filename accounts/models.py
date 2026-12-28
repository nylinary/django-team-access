from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models


class UserManager(BaseUserManager):
    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("Email is required")
        user = self.model(email=self.normalize_email(email), **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        return self.create_user(email, password, is_staff=True, is_superuser=True, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    USERNAME_FIELD = "email"

    email = models.EmailField(unique=True)
    name = models.CharField(max_length=200, blank=True)
    is_staff = models.BooleanField(default=False)  # can sign in to the admin
    is_active = models.BooleanField(default=True)
    is_blocked = models.BooleanField(default=False)  # used for customers
    created_at = models.DateTimeField(auto_now_add=True)

    objects = UserManager()

    class Meta:
        indexes = [
            # Finds a few hundred staff users among tens of millions of customers.
            models.Index(fields=["email"], name="accounts_staff_email", condition=models.Q(is_staff=True)),
        ]
        permissions = [
            ("block_user", "Can block customer"),
            ("unblock_user", "Can unblock customer"),
            ("export_user", "Can export customer data"),
        ]
