from django.test import TestCase

from apps.app.models.item import Item
from apps.app.models.menu import Menu
from apps.app.models.restaurant import Restaurant
from apps.app.models.section import Section
from apps.app.models.variation import Variation
from apps.app.serializers.category import CategorySerializer
from apps.app.serializers.item import ItemSerializer
from apps.app.serializers.menu import MenuSerializer
from apps.app.serializers.reorder import ReorderSerializer
from apps.app.serializers.restaurant import RestaurantSerializer
from apps.app.serializers.section import SectionSerializer
from apps.auth.serializers.user import (
    CreateUserSerializer,
    MeSerializer,
    UserSerializer,
)
from apps.qr.serializers.qrcode import QRCodeGenerateSerializer
from tests.helpers import create_hierarchy, create_user


class ReorderSerializerTests(TestCase):
    def test_valid_order(self):
        serializer = ReorderSerializer(data={"order": [3, 1, 2]})

        self.assertTrue(serializer.is_valid())
        self.assertEqual(serializer.validated_data["order"], [3, 1, 2])

    def test_rejects_duplicates(self):
        serializer = ReorderSerializer(data={"order": [1, 1]})

        self.assertFalse(serializer.is_valid())
        self.assertIn("order", serializer.errors)

    def test_rejects_empty_and_missing(self):
        self.assertFalse(ReorderSerializer(data={"order": []}).is_valid())
        self.assertFalse(ReorderSerializer(data={}).is_valid())


class QRCodeGenerateSerializerTests(TestCase):
    def test_valid_with_defaults(self):
        serializer = QRCodeGenerateSerializer(data={"text": "hello"})

        self.assertTrue(serializer.is_valid())
        self.assertEqual(serializer.validated_data["fill_color"], "black")
        self.assertEqual(serializer.validated_data["back_color"], "white")

    def test_rejects_invalid_colors(self):
        serializer = QRCodeGenerateSerializer(
            data={
                "text": "hello",
                "fill_color": "invalid",
                "back_color": "invalid",
            }
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("fill_color", serializer.errors)
        self.assertIn("back_color", serializer.errors)


class UserSerializerTests(TestCase):
    def setUp(self):
        self.user = create_user(username="user", password="oldpassword")

    def test_create_user_hashes_password(self):
        serializer = CreateUserSerializer(
            data={
                "username": "new",
                "password": "secret123",
                "first_name": "New",
                "last_name": "User",
                "email": "new@example.com",
            }
        )
        self.assertTrue(serializer.is_valid())
        user = serializer.save()

        self.assertTrue(user.check_password("secret123"))
        self.assertNotIn("password", serializer.data)

    def test_user_serializer_update_password(self):
        serializer = UserSerializer(
            instance=self.user,
            data={"first_name": "Updated", "password": "newpassword"},
            partial=True,
        )
        self.assertTrue(serializer.is_valid())
        serializer.save()

        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, "Updated")
        self.assertTrue(self.user.check_password("newpassword"))
        self.assertFalse(self.user.check_password("oldpassword"))

    def test_user_serializer_update_without_password(self):
        serializer = UserSerializer(
            instance=self.user,
            data={"first_name": "Updated"},
            partial=True,
        )
        self.assertTrue(serializer.is_valid())
        serializer.save()

        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, "Updated")
        self.assertTrue(self.user.check_password("oldpassword"))

    def test_me_serializer_read_only_fields(self):
        serializer = MeSerializer(
            instance=self.user,
            data={"username": "changed", "is_staff": True, "first_name": "Me"},
            partial=True,
        )
        self.assertTrue(serializer.is_valid())
        serializer.save()

        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, "Me")
        self.assertEqual(self.user.username, "user")
        self.assertFalse(self.user.is_staff)


class RestaurantSerializerTests(TestCase):
    def setUp(self):
        self.data = create_hierarchy()
        self.restaurant = self.data["restaurant"]
        self.active = create_user(username="active")
        self.inactive = create_user(username="inactive", is_active=False)
        self.restaurant.moderators.add(self.active, self.inactive)
        Menu.objects.create(name="Active menu", restaurant=self.restaurant, order=20)
        Menu.objects.create(
            name="Inactive menu",
            restaurant=self.restaurant,
            is_active=False,
            order=30,
        )

    def test_serializes_only_active_relations(self):
        data = RestaurantSerializer(self.restaurant).data

        self.assertEqual(
            [moderator["username"] for moderator in data["moderators"]], ["active"]
        )
        self.assertEqual(
            [menu["name"] for menu in data["menus"]],
            ["Menu 1", "Active menu"],
        )
        self.assertNotIn("moderator_ids", data)

    def test_writes_moderator_ids(self):
        restaurant = Restaurant.objects.create(name="New", phone="+905551112233")
        serializer = RestaurantSerializer(
            instance=restaurant,
            data={"moderator_ids": [self.active.id]},
            partial=True,
        )
        self.assertTrue(serializer.is_valid())
        serializer.save()

        self.assertEqual(list(restaurant.moderators.all()), [self.active])

    def test_requires_valid_phone(self):
        serializer = RestaurantSerializer(data={"name": "New", "phone": "not-a-phone"})

        self.assertFalse(serializer.is_valid())
        self.assertIn("phone", serializer.errors)


class NestedSerializerTests(TestCase):
    def setUp(self):
        self.data = create_hierarchy()

    def test_menu_serializer_only_active_categories(self):
        category_model = self.data["category"].__class__
        category_model.objects.create(
            name="Inactive",
            menu=self.data["menu"],
            is_active=False,
        )

        data = MenuSerializer(self.data["menu"]).data

        self.assertEqual(
            [category["name"] for category in data["categories"]],
            ["Category 1"],
        )

    def test_category_serializer_only_active_sections(self):
        Section.objects.create(
            name="Inactive",
            category=self.data["category"],
            is_active=False,
        )

        data = CategorySerializer(self.data["category"]).data

        self.assertEqual(
            [section["name"] for section in data["sections"]], ["Section 1"]
        )

    def test_section_serializer_only_active_items(self):
        Item.objects.create(
            name="Inactive",
            section=self.data["section"],
            price="1.00",
            is_active=False,
        )

        data = SectionSerializer(self.data["section"]).data

        self.assertEqual([item["name"] for item in data["items"]], ["Item 1"])

    def test_item_serializer_only_active_variations(self):
        Variation.objects.create(
            name="Inactive",
            item=self.data["item"],
            price="1.00",
            is_active=False,
        )

        data = ItemSerializer(self.data["item"]).data

        self.assertEqual(
            [variation["name"] for variation in data["variations"]],
            ["Variation 1"],
        )
