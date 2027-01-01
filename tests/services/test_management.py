from io import StringIO

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase, override_settings


class CreateAdminCommandTests(TestCase):
    @override_settings(
        ADMIN_USERNAME="root",
        ADMIN_EMAIL="root@example.com",
        ADMIN_PASSWORD="rootpassword",
    )
    def test_creates_admin_when_missing(self):
        out = StringIO()

        call_command("create_admin", stdout=out)

        admin = User.objects.get(username="root")
        self.assertTrue(admin.is_superuser)
        self.assertTrue(admin.is_staff)
        self.assertEqual(admin.email, "root@example.com")
        self.assertTrue(admin.check_password("rootpassword"))
        self.assertIn("Admin user created successfully.", out.getvalue())

    @override_settings(
        ADMIN_USERNAME="root",
        ADMIN_EMAIL="root@example.com",
        ADMIN_PASSWORD="rootpassword",
    )
    def test_does_not_create_duplicate_admin(self):
        User.objects.create_superuser(
            username="root",
            email="root@example.com",
            password="rootpassword",
        )
        out = StringIO()

        call_command("create_admin", stdout=out)

        self.assertEqual(User.objects.count(), 1)
        self.assertIn("Admin user already exists.", out.getvalue())
