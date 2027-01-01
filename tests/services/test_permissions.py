from types import SimpleNamespace

from django.test import TestCase

from apps.app.permissions.moderator import IsModerator
from tests.helpers import create_hierarchy, create_user


class IsModeratorTests(TestCase):
    def setUp(self):
        self.data = create_hierarchy()
        self.restaurant = self.data["restaurant"]
        self.moderator = create_user(username="moderator")
        self.other = create_user(username="other")
        self.staff = create_user(username="staff", is_staff=True)
        self.restaurant.moderators.add(self.moderator)
        self.permission = IsModerator()

    def test_is_moderator_helper(self):
        self.assertTrue(IsModerator._is_moderator(self.moderator, self.restaurant))
        self.assertFalse(IsModerator._is_moderator(self.other, self.restaurant))

    def test_get_restaurant_from_obj(self):
        expected = self.restaurant
        for key in ("restaurant", "menu", "category", "section", "item", "variation"):
            with self.subTest(key=key):
                self.assertEqual(
                    IsModerator._get_restaurant_from_obj(self.data[key]), expected
                )

        self.assertIsNone(IsModerator._get_restaurant_from_obj(object()))

    def test_get_restaurant_from_request(self):
        mappings = {
            "restaurant_id": self.restaurant.id,
            "menu_id": self.data["menu"].id,
            "category_id": self.data["category"].id,
            "section_id": self.data["section"].id,
            "item_id": self.data["item"].id,
            "variation_id": self.data["variation"].id,
        }
        for field, value in mappings.items():
            with self.subTest(field=field):
                request = SimpleNamespace(data={field: value})
                self.assertEqual(
                    IsModerator._get_restaurant_from_request(request),
                    self.restaurant,
                )

        request = SimpleNamespace(data={"unknown": 1})
        self.assertIsNone(IsModerator._get_restaurant_from_request(request))

        request = SimpleNamespace(data={"menu_id": 999999})
        self.assertIsNone(IsModerator._get_restaurant_from_request(request))

    def test_has_permission(self):
        request = SimpleNamespace(
            user=self.staff, data={"restaurant_id": self.restaurant.id}
        )
        self.assertTrue(self.permission.has_permission(request, None))

        request = SimpleNamespace(
            user=self.moderator, data={"restaurant_id": self.restaurant.id}
        )
        self.assertTrue(self.permission.has_permission(request, None))

        request = SimpleNamespace(
            user=self.other, data={"restaurant_id": self.restaurant.id}
        )
        self.assertFalse(self.permission.has_permission(request, None))

        request = SimpleNamespace(user=self.other, data={})
        self.assertTrue(self.permission.has_permission(request, None))

    def test_has_object_permission(self):
        request = SimpleNamespace(user=self.staff)
        self.assertTrue(
            self.permission.has_object_permission(request, None, self.data["variation"])
        )

        request = SimpleNamespace(user=self.moderator)
        self.assertTrue(
            self.permission.has_object_permission(request, None, self.data["item"])
        )

        request = SimpleNamespace(user=self.other)
        self.assertFalse(
            self.permission.has_object_permission(request, None, self.data["item"])
        )

        request = SimpleNamespace(user=self.moderator)
        self.assertFalse(self.permission.has_object_permission(request, None, object()))
