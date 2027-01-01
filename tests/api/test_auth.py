from django.contrib.auth.models import User
from rest_framework.test import APITestCase

from tests.helpers import create_user


class AuthEndpointTests(APITestCase):
    def setUp(self):
        self.admin = create_user(
            username="admin",
            password="adminpassword",
            is_staff=True,
            is_superuser=True,
        )
        self.user = create_user(username="user", password="userpassword")

    def test_login_returns_tokens(self):
        response = self.client.post(
            "/api/auth/login/",
            {"username": "user", "password": "userpassword"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("access", response.json())
        self.assertIn("refresh", response.json())

    def test_login_rejects_invalid_credentials(self):
        response = self.client.post(
            "/api/auth/login/",
            {"username": "user", "password": "wrong"},
            format="json",
        )

        self.assertEqual(response.status_code, 401)

    def test_refresh_returns_new_tokens(self):
        login_response = self.client.post(
            "/api/auth/login/",
            {"username": "user", "password": "userpassword"},
            format="json",
        )
        refresh_token = login_response.json()["refresh"]

        response = self.client.post(
            "/api/auth/refresh/",
            {"refresh": refresh_token},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("access", response.json())
        self.assertIn("refresh", response.json())

    def test_refresh_rejects_invalid_token(self):
        response = self.client.post(
            "/api/auth/refresh/",
            {"refresh": "invalid-token"},
            format="json",
        )

        self.assertEqual(response.status_code, 401)

    def test_list_users_requires_admin(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.get("/api/auth/users/")

        self.assertEqual(response.status_code, 403)

    def test_list_users_as_admin(self):
        self.client.force_authenticate(user=self.admin)
        response = self.client.get("/api/auth/users/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()), 2)

    def test_list_users_anonymous(self):
        response = self.client.get("/api/auth/users/")

        self.assertEqual(response.status_code, 401)

    def test_filter_users(self):
        self.client.force_authenticate(user=self.admin)
        response = self.client.get("/api/auth/users/?username__icontains=adm")

        self.assertEqual(response.status_code, 200)
        self.assertEqual([user["username"] for user in response.json()], ["admin"])

    def test_create_user_is_public_and_hashes_password(self):
        response = self.client.post(
            "/api/auth/users/",
            {
                "username": "newuser",
                "password": "secret123",
                "first_name": "New",
                "last_name": "User",
                "email": "new@example.com",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertNotIn("password", response.json())
        created = User.objects.get(username="newuser")
        self.assertTrue(created.check_password("secret123"))
        self.assertEqual(created.email, "new@example.com")

    def test_create_user_duplicate_username(self):
        response = self.client.post(
            "/api/auth/users/",
            {"username": "user", "password": "secret123"},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("username", response.json())

    def test_retrieve_user_as_admin(self):
        self.client.force_authenticate(user=self.admin)
        response = self.client.get(f"/api/auth/users/{self.user.id}/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["username"], "user")

    def test_update_user_as_admin_changes_password(self):
        self.client.force_authenticate(user=self.admin)
        response = self.client.patch(
            f"/api/auth/users/{self.user.id}/",
            {"first_name": "Updated", "password": "newpassword"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotIn("password", response.json())
        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, "Updated")
        self.assertTrue(self.user.check_password("newpassword"))

    def test_destroy_user_soft_deletes(self):
        self.client.force_authenticate(user=self.admin)
        response = self.client.delete(f"/api/auth/users/{self.user.id}/")

        self.assertEqual(response.status_code, 204)
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_active)

    def test_me_requires_authentication(self):
        response = self.client.get("/api/auth/users/me/")

        self.assertEqual(response.status_code, 401)

    def test_me_retrieve(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.get("/api/auth/users/me/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["username"], "user")

    def test_me_update_ignores_read_only_fields(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.patch(
            "/api/auth/users/me/",
            {
                "first_name": "Me",
                "username": "changed",
                "is_staff": True,
                "password": "changedpassword",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, "Me")
        self.assertEqual(self.user.username, "user")
        self.assertFalse(self.user.is_staff)
        self.assertTrue(self.user.check_password("changedpassword"))

    def test_me_delete_soft_deletes(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.delete("/api/auth/users/me/")

        self.assertEqual(response.status_code, 204)
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_active)
