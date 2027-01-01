from django.test import TestCase

from apps.app.models.restaurant import Restaurant
from apps.auth.filters.user import UserFilter
from tests.helpers import create_user


class UserFilterTests(TestCase):
    def setUp(self):
        self.admin = create_user(username="admin", is_staff=True, is_superuser=True)
        self.user = create_user(username="member", first_name="Ali")
        restaurant = Restaurant.objects.create(name="Kebab House")
        restaurant.moderators.add(self.user)

    def test_filter_by_username(self):
        filterset = UserFilter(
            {"username__icontains": "adm"}, queryset=self.admin.__class__.objects.all()
        )

        self.assertEqual(list(filterset.qs), [self.admin])

    def test_filter_by_restaurant(self):
        filterset = UserFilter(
            {"restaurants__name__icontains": "kebab"},
            queryset=self.admin.__class__.objects.all(),
        )

        self.assertEqual(list(filterset.qs), [self.user])

    def test_filter_by_boolean(self):
        filterset = UserFilter(
            {"is_staff": "false"}, queryset=self.admin.__class__.objects.all()
        )

        self.assertTrue(filterset.is_valid())
        self.assertEqual(list(filterset.qs), [self.user])
