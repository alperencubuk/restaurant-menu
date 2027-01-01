import json
from types import SimpleNamespace

from django.db.models import F
from django.http import QueryDict
from django.test import TestCase

from apps.app.models.category import Category
from apps.app.views.category import CategoryViewSet
from config.filters import AutoFilterBackend
from tests.helpers import create_hierarchy


def make_request(params=()):
    query = QueryDict(mutable=True)
    for key, value in params:
        query.appendlist(key, value)
    return SimpleNamespace(query_params=query)


def make_view(**attrs):
    view = CategoryViewSet()
    view.action = "list"
    view.format_kwarg = None
    for key, value in attrs.items():
        setattr(view, key, value)
    return view


class AutoFilterBackendTests(TestCase):
    def setUp(self):
        self.data = create_hierarchy()
        self.menu = self.data["menu"]
        self.category = self.data["category"]
        self.other = Category.objects.create(name="Dessert", menu=self.menu, order=20)
        self.inactive = Category.objects.create(
            name="Inactive", menu=self.menu, order=30, is_active=False
        )
        self.backend = AutoFilterBackend()
        self.queryset = Category.objects.all()

    def filter(self, params, view=None):
        view = view or make_view()
        return self.backend.filter_queryset(make_request(params), self.queryset, view)

    def test_filters_by_serializer_field(self):
        result = self.filter([("name__icontains", "cat")])

        self.assertEqual(list(result), [self.category])

    def test_filters_with_boolean_conversion(self):
        result = self.filter([("is_active", "false")])

        self.assertEqual(list(result), [self.inactive])

    def test_filters_multiple_values_or_and_multiple_params_and(self):
        result = self.filter(
            [("name", "Category 1"), ("name", "Dessert"), ("menu", self.menu.id)]
        )
        self.assertEqual(set(result), {self.category, self.other})

        result = self.filter(
            [("name", "Category 1"), ("name", "Dessert"), ("is_active", "true")]
        )
        self.assertEqual(set(result), {self.category, self.other})

        result = self.filter([("name", "Category 1"), ("is_active", "false")])
        self.assertEqual(list(result), [])

    def test_filters_in_lookup(self):
        result = self.filter([("name__in", "Category 1,Dessert")])

        self.assertEqual(set(result), {self.category, self.other})

    def test_ordering(self):
        result = self.filter([("ordering", "-order")])

        self.assertEqual(list(result), [self.inactive, self.other, self.category])

    def test_ordering_ignores_invalid_terms(self):
        result = self.filter([("ordering", "unknown,-order")])

        self.assertEqual(list(result), [self.inactive, self.other, self.category])

    def test_ignores_unknown_and_reserved_params(self):
        result = self.filter([("unknown", "x"), ("page", "1"), ("_internal", "y")])

        self.assertEqual(result.count(), 3)

    def test_respects_excluded_fields(self):
        view = make_view(filter_exclude_fields=("name",))

        result = self.filter([("name", "Dessert"), ("ordering", "name")], view)

        self.assertEqual(result.count(), 3)

    def test_casts_non_text_field_for_text_lookup(self):
        result = self.filter([("order__icontains", "10")])

        self.assertEqual(list(result), [self.category])

    def test_can_filter_without_serializer_mapping(self):
        view = make_view(filter_only_serializer_fields=False)

        result = self.filter(
            [("menu__name__icontains", "Menu"), ("name__icontains", "cat")], view
        )

        self.assertEqual(list(result), [self.category])

    def test_prepare_value(self):
        self.assertTrue(AutoFilterBackend.prepare_value("true", "isnull", False, None))
        self.assertFalse(AutoFilterBackend.prepare_value("0", "isnull", False, None))
        with self.assertRaises(ValueError):
            AutoFilterBackend.prepare_value("maybe", "isnull", False, None)

        self.assertEqual(
            AutoFilterBackend.prepare_value('{"a": 1}', None, True, None),
            {"a": 1},
        )
        self.assertEqual(
            AutoFilterBackend.prepare_value("not-json", None, True, None), "not-json"
        )
        self.assertEqual(
            AutoFilterBackend.prepare_value("true", None, False, None), "true"
        )
        self.assertEqual(
            AutoFilterBackend.prepare_value("1,2", "in", False, None), ["1", "2"]
        )
        self.assertEqual(
            AutoFilterBackend.prepare_value("1,2", "range", False, None), ["1", "2"]
        )
        with self.assertRaises(ValueError):
            AutoFilterBackend.prepare_value("1", "range", False, None)

    def test_prepare_value_converts_boolean_fields(self):
        field = Category._meta.get_field("is_active")

        self.assertTrue(AutoFilterBackend.prepare_value("true", None, False, field))
        self.assertFalse(AutoFilterBackend.prepare_value("false", None, False, field))
        self.assertEqual(
            AutoFilterBackend.prepare_value("other", None, False, field), "other"
        )

    def test_split_lookup(self):
        lhs, lookup, field = self.backend.split_lookup(self.queryset, "name__icontains")
        self.assertEqual((lhs, lookup), ("name", "icontains"))
        self.assertEqual(field.name, "name")

        lhs, lookup, field = self.backend.split_lookup(self.queryset, "order")
        self.assertEqual((lhs, lookup), ("order", None))
        self.assertEqual(field.name, "order")

        lhs, lookup, _ = self.backend.split_lookup(self.queryset, "missing__field")
        self.assertEqual((lhs, lookup), ("missing__field", None))

    def test_get_serializer_fields(self):
        fields = self.backend.get_serializer_fields(make_view())

        self.assertEqual(fields["name"], "name")
        self.assertEqual(fields["menu_id"], "menu")

    def test_helper_methods(self):
        self.assertEqual(AutoFilterBackend.as_tuple(None), ())
        self.assertEqual(AutoFilterBackend.as_tuple("a"), ("a",))
        self.assertEqual(AutoFilterBackend.as_tuple(["a", "b"]), ("a", "b"))
        self.assertTrue(AutoFilterBackend.is_excluded("name", ("name",)))
        self.assertTrue(AutoFilterBackend.is_excluded("name__x", ("name",)))
        self.assertFalse(AutoFilterBackend.is_excluded("other", ("name",)))

    def test_get_unique_alias_avoids_collisions(self):
        queryset = self.queryset.alias(_uf_text_0=F("name"))

        self.assertEqual(
            AutoFilterBackend.get_unique_alias(queryset, "_uf_text_0"), "_uf_text_0_"
        )
        self.assertEqual(AutoFilterBackend.get_unique_alias(queryset, "name"), "name_")

    def test_get_output_field_returns_none_for_invalid_path(self):
        self.assertIsNone(
            AutoFilterBackend.get_output_field(self.queryset, "not_a_field")
        )

    def test_prepare_value_json(self):
        self.assertEqual(
            json.loads('{"a": 1}'),
            AutoFilterBackend.prepare_value('{"a": 1}', None, True, None),
        )
