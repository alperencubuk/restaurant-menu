from decimal import Decimal

from rest_framework.test import APITestCase

from apps.app.models.category import Category
from apps.app.models.item import Item
from apps.app.models.menu import Menu
from apps.app.models.restaurant import Restaurant
from apps.app.models.section import Section
from apps.app.models.variation import Variation
from tests.helpers import create_hierarchy, create_user


class AppEndpointTestCase(APITestCase):
    def setUp(self):
        self.data = create_hierarchy()
        self.restaurant = self.data["restaurant"]
        self.menu = self.data["menu"]
        self.category = self.data["category"]
        self.section = self.data["section"]
        self.item = self.data["item"]
        self.variation = self.data["variation"]
        self.staff = create_user(username="staff", is_staff=True)
        self.moderator = create_user(username="moderator")
        self.other = create_user(username="other")
        self.restaurant.moderators.add(self.moderator)


class RestaurantEndpointTests(AppEndpointTestCase):
    url = "/api/app/restaurants/"

    def test_list_and_retrieve_are_public(self):
        detail = self.client.get(f"{self.url}{self.restaurant.id}/")

        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.json()["name"], "Restaurant 1")

        listing = self.client.get(self.url)
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(len(listing.json()), 1)

    def test_nested_active_relations(self):
        inactive_user = create_user(username="inactive", is_active=False)
        self.restaurant.moderators.add(inactive_user)
        Menu.objects.create(
            name="Inactive menu", restaurant=self.restaurant, is_active=False
        )

        response = self.client.get(f"{self.url}{self.restaurant.id}/")

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual([menu["name"] for menu in data["menus"]], ["Menu 1"])
        self.assertEqual(
            [user["username"] for user in data["moderators"]], ["moderator"]
        )
        self.assertNotIn("moderator_ids", data)

    def test_create_requires_staff(self):
        self.client.force_authenticate(user=self.other)
        response = self.client.post(
            self.url,
            {"name": "New", "phone": "+905551112233"},
            format="json",
        )

        self.assertEqual(response.status_code, 403)

    def test_create_as_staff_with_moderators(self):
        self.client.force_authenticate(user=self.staff)
        response = self.client.post(
            self.url,
            {
                "name": "New",
                "phone": "+905551112233",
                "moderator_ids": [self.moderator.id],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        created = Restaurant.objects.get(id=response.json()["id"])
        self.assertEqual(list(created.moderators.all()), [self.moderator])

    def test_update_and_delete_as_staff(self):
        self.client.force_authenticate(user=self.staff)
        update = self.client.patch(
            f"{self.url}{self.restaurant.id}/",
            {"name": "Updated"},
            format="json",
        )
        self.assertEqual(update.status_code, 200)
        self.assertEqual(update.json()["name"], "Updated")

        delete = self.client.delete(f"{self.url}{self.restaurant.id}/")
        self.assertEqual(delete.status_code, 204)
        self.assertFalse(Restaurant.objects.filter(id=self.restaurant.id).exists())

    def test_filter_and_ordering(self):
        Restaurant.objects.create(name="Another", phone="+905551112233", order=20)

        response = self.client.get(f"{self.url}?name__icontains=another")
        self.assertEqual(response.status_code, 200)
        self.assertEqual([item["name"] for item in response.json()], ["Another"])

        response = self.client.get(f"{self.url}?ordering=-order")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [item["name"] for item in response.json()], ["Another", "Restaurant 1"]
        )


class MenuEndpointTests(AppEndpointTestCase):
    url = "/api/app/menus/"

    def test_list_retrieve_and_create(self):
        self.assertEqual(self.client.get(self.url).status_code, 200)
        self.assertEqual(self.client.get(f"{self.url}{self.menu.id}/").status_code, 200)

        self.client.force_authenticate(user=self.staff)
        response = self.client.post(
            self.url,
            {"name": "Menu 2", "restaurant_id": self.restaurant.id},
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["restaurant_id"], self.restaurant.id)

    def test_nested_categories_only_active(self):
        Category.objects.create(name="Inactive", menu=self.menu, is_active=False)

        response = self.client.get(f"{self.url}{self.menu.id}/")

        self.assertEqual(
            [category["name"] for category in response.json()["categories"]],
            ["Category 1"],
        )

    def test_moderator_can_create_and_update(self):
        self.client.force_authenticate(user=self.moderator)
        create = self.client.post(
            self.url,
            {"name": "Moderator menu", "restaurant_id": self.restaurant.id},
            format="json",
        )
        self.assertEqual(create.status_code, 201)

        update = self.client.patch(
            f"{self.url}{self.menu.id}/", {"name": "Updated"}, format="json"
        )
        self.assertEqual(update.status_code, 200)
        self.assertEqual(update.json()["name"], "Updated")

    def test_non_moderator_cannot_mutate(self):
        self.client.force_authenticate(user=self.other)
        create = self.client.post(
            self.url,
            {"name": "Denied", "restaurant_id": self.restaurant.id},
            format="json",
        )
        self.assertEqual(create.status_code, 403)

        update = self.client.patch(
            f"{self.url}{self.menu.id}/", {"name": "Denied"}, format="json"
        )
        self.assertEqual(update.status_code, 403)

    def test_filter_by_restaurant(self):
        response = self.client.get(f"{self.url}?restaurant_id={self.restaurant.id}")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()), 1)

    def test_delete_as_staff(self):
        self.client.force_authenticate(user=self.staff)
        response = self.client.delete(f"{self.url}{self.menu.id}/")

        self.assertEqual(response.status_code, 204)
        self.assertFalse(Menu.objects.filter(id=self.menu.id).exists())


class CategoryEndpointTests(AppEndpointTestCase):
    url = "/api/app/categories/"

    def test_list_retrieve_and_create(self):
        self.assertEqual(self.client.get(self.url).status_code, 200)
        self.assertEqual(
            self.client.get(f"{self.url}{self.category.id}/").status_code, 200
        )

        self.client.force_authenticate(user=self.staff)
        response = self.client.post(
            self.url,
            {"name": "Category 2", "menu_id": self.menu.id},
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["menu_id"], self.menu.id)

    def test_nested_sections_only_active(self):
        Section.objects.create(name="Hidden", category=self.category, is_active=False)

        response = self.client.get(f"{self.url}{self.category.id}/")

        self.assertEqual(
            [section["name"] for section in response.json()["sections"]],
            ["Section 1"],
        )

    def test_moderator_can_mutate_and_other_cannot(self):
        self.client.force_authenticate(user=self.moderator)
        update = self.client.patch(
            f"{self.url}{self.category.id}/", {"name": "Updated"}, format="json"
        )
        self.assertEqual(update.status_code, 200)

        self.client.force_authenticate(user=self.other)
        update = self.client.patch(
            f"{self.url}{self.category.id}/", {"name": "Denied"}, format="json"
        )
        self.assertEqual(update.status_code, 403)

    def test_delete_as_staff(self):
        self.client.force_authenticate(user=self.staff)
        response = self.client.delete(f"{self.url}{self.category.id}/")

        self.assertEqual(response.status_code, 204)
        self.assertFalse(Category.objects.filter(id=self.category.id).exists())

    def test_filter_and_ordering(self):
        Category.objects.create(name="Zeta", menu=self.menu, order=20)

        response = self.client.get(f"{self.url}?name__icontains=zeta")
        self.assertEqual([item["name"] for item in response.json()], ["Zeta"])

        response = self.client.get(f"{self.url}?ordering=-order")
        self.assertEqual(
            [item["name"] for item in response.json()], ["Zeta", "Category 1"]
        )


class SectionEndpointTests(AppEndpointTestCase):
    url = "/api/app/sections/"

    def test_list_retrieve_and_create(self):
        self.assertEqual(self.client.get(self.url).status_code, 200)
        self.assertEqual(
            self.client.get(f"{self.url}{self.section.id}/").status_code, 200
        )

        self.client.force_authenticate(user=self.staff)
        response = self.client.post(
            self.url,
            {"name": "Section 2", "category_id": self.category.id},
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["category_id"], self.category.id)

    def test_nested_items_only_active(self):
        Item.objects.create(
            name="Hidden",
            section=self.section,
            price=Decimal("1.00"),
            is_active=False,
        )

        response = self.client.get(f"{self.url}{self.section.id}/")

        self.assertEqual(
            [item["name"] for item in response.json()["items"]], ["Item 1"]
        )

    def test_moderator_can_mutate_and_other_cannot(self):
        self.client.force_authenticate(user=self.moderator)
        update = self.client.patch(
            f"{self.url}{self.section.id}/", {"name": "Updated"}, format="json"
        )
        self.assertEqual(update.status_code, 200)

        self.client.force_authenticate(user=self.other)
        update = self.client.patch(
            f"{self.url}{self.section.id}/", {"name": "Denied"}, format="json"
        )
        self.assertEqual(update.status_code, 403)

    def test_delete_as_staff(self):
        self.client.force_authenticate(user=self.staff)
        response = self.client.delete(f"{self.url}{self.section.id}/")

        self.assertEqual(response.status_code, 204)
        self.assertFalse(Section.objects.filter(id=self.section.id).exists())


class ItemEndpointTests(AppEndpointTestCase):
    url = "/api/app/items/"

    def test_list_retrieve_and_create(self):
        self.assertEqual(self.client.get(self.url).status_code, 200)
        self.assertEqual(self.client.get(f"{self.url}{self.item.id}/").status_code, 200)

        self.client.force_authenticate(user=self.staff)
        response = self.client.post(
            self.url,
            {
                "name": "Item 2",
                "section_id": self.section.id,
                "price": "9.99",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["section_id"], self.section.id)

    def test_nested_variations_only_active(self):
        Variation.objects.create(
            name="Hidden",
            item=self.item,
            price=Decimal("1.00"),
            is_active=False,
        )

        response = self.client.get(f"{self.url}{self.item.id}/")

        self.assertEqual(
            [variation["name"] for variation in response.json()["variations"]],
            ["Variation 1"],
        )

    def test_moderator_can_mutate_and_other_cannot(self):
        self.client.force_authenticate(user=self.moderator)
        update = self.client.patch(
            f"{self.url}{self.item.id}/", {"name": "Updated"}, format="json"
        )
        self.assertEqual(update.status_code, 200)

        self.client.force_authenticate(user=self.other)
        update = self.client.patch(
            f"{self.url}{self.item.id}/", {"name": "Denied"}, format="json"
        )
        self.assertEqual(update.status_code, 403)

    def test_delete_as_staff(self):
        self.client.force_authenticate(user=self.staff)
        response = self.client.delete(f"{self.url}{self.item.id}/")

        self.assertEqual(response.status_code, 204)
        self.assertFalse(Item.objects.filter(id=self.item.id).exists())

    def test_filter_by_price(self):
        Item.objects.create(
            name="Expensive",
            section=self.section,
            price=Decimal("100.00"),
        )

        response = self.client.get(f"{self.url}?price__gte=50")

        self.assertEqual(response.status_code, 200)
        self.assertEqual([item["name"] for item in response.json()], ["Expensive"])


class VariationEndpointTests(AppEndpointTestCase):
    url = "/api/app/variations/"

    def test_list_retrieve_and_create(self):
        self.assertEqual(self.client.get(self.url).status_code, 200)
        self.assertEqual(
            self.client.get(f"{self.url}{self.variation.id}/").status_code, 200
        )

        self.client.force_authenticate(user=self.staff)
        response = self.client.post(
            self.url,
            {
                "name": "Variation 2",
                "item_id": self.item.id,
                "price": "18.50",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["item_id"], self.item.id)

    def test_moderator_can_mutate_and_other_cannot(self):
        self.client.force_authenticate(user=self.moderator)
        update = self.client.patch(
            f"{self.url}{self.variation.id}/", {"name": "Updated"}, format="json"
        )
        self.assertEqual(update.status_code, 200)

        self.client.force_authenticate(user=self.other)
        update = self.client.patch(
            f"{self.url}{self.variation.id}/", {"name": "Denied"}, format="json"
        )
        self.assertEqual(update.status_code, 403)

    def test_delete_as_staff(self):
        self.client.force_authenticate(user=self.staff)
        response = self.client.delete(f"{self.url}{self.variation.id}/")

        self.assertEqual(response.status_code, 204)
        self.assertFalse(Variation.objects.filter(id=self.variation.id).exists())


class ReorderEndpointTests(AppEndpointTestCase):
    def test_reorder_all_resources(self):
        self.client.force_authenticate(user=self.staff)
        cases = [
            (
                "restaurants",
                [
                    self.restaurant,
                    Restaurant.objects.create(name="R2", order=20),
                    Restaurant.objects.create(name="R3", order=30),
                ],
            ),
            (
                "menus",
                [
                    self.menu,
                    Menu.objects.create(
                        name="M2", restaurant=self.restaurant, order=20
                    ),
                    Menu.objects.create(
                        name="M3", restaurant=self.restaurant, order=30
                    ),
                ],
            ),
            (
                "categories",
                [
                    self.category,
                    Category.objects.create(name="C2", menu=self.menu, order=20),
                    Category.objects.create(name="C3", menu=self.menu, order=30),
                ],
            ),
            (
                "sections",
                [
                    self.section,
                    Section.objects.create(name="S2", category=self.category, order=20),
                    Section.objects.create(name="S3", category=self.category, order=30),
                ],
            ),
            (
                "items",
                [
                    self.item,
                    Item.objects.create(
                        name="I2", section=self.section, price=Decimal("1.00"), order=20
                    ),
                    Item.objects.create(
                        name="I3", section=self.section, price=Decimal("1.00"), order=30
                    ),
                ],
            ),
            (
                "variations",
                [
                    self.variation,
                    Variation.objects.create(
                        name="V2", item=self.item, price=Decimal("1.00"), order=20
                    ),
                    Variation.objects.create(
                        name="V3", item=self.item, price=Decimal("1.00"), order=30
                    ),
                ],
            ),
        ]

        for path, objects in cases:
            with self.subTest(path=path):
                first, second, third = objects
                new_order = [third.id, first.id, second.id]

                response = self.client.post(
                    f"/api/app/{path}/reorder/",
                    {"order": new_order},
                    format="json",
                )

                self.assertEqual(response.status_code, 200, response.data)
                self.assertEqual(list(response.json()["order"]), new_order)
                model = third.__class__
                for position, obj in enumerate(new_order, start=1):
                    self.assertEqual(model.objects.get(id=obj).order, position)

    def test_reorder_validates_unique_and_non_empty_ids(self):
        self.client.force_authenticate(user=self.staff)
        url = "/api/app/categories/reorder/"

        duplicate = self.client.post(
            url, {"order": [self.category.id, self.category.id]}, format="json"
        )
        self.assertEqual(duplicate.status_code, 400)

        empty = self.client.post(url, {"order": []}, format="json")
        self.assertEqual(empty.status_code, 400)

        missing = self.client.post(url, {}, format="json")
        self.assertEqual(missing.status_code, 400)

    def test_reorder_requires_admin_for_restaurants(self):
        self.client.force_authenticate(user=self.moderator)
        response = self.client.post(
            "/api/app/restaurants/reorder/",
            {"order": [self.restaurant.id]},
            format="json",
        )

        self.assertEqual(response.status_code, 403)
