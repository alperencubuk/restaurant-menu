import json
from typing import ClassVar

from django.conf import settings
from django.core.exceptions import FieldDoesNotExist, FieldError
from django.db import models
from django.db.models import F, Q
from django.db.models.functions import Cast


class AutoFilterBackend:
    RESERVED: ClassVar[set[str]] = {
        "format",
        "ordering",
        "search",
        "page",
        "page_size",
        "limit",
        "offset",
    }

    TEXT_LOOKUPS: ClassVar[set[str]] = {
        "contains",
        "icontains",
        "startswith",
        "istartswith",
        "endswith",
        "iendswith",
        "iexact",
        "regex",
        "iregex",
    }

    IGNORE_ERRORS: ClassVar[tuple] = (
        FieldError,
        FieldDoesNotExist,
        TypeError,
        ValueError,
        LookupError,
        AttributeError,
    )

    def filter_queryset(self, request, queryset, view):
        queryset = self.apply_ordering(request, queryset, view)
        return self.apply_filters(request, queryset, view)

    def apply_filters(self, request, queryset, view):
        only_serializer = self.get_only_serializer_setting(view, "filter")
        serializer_fields = self.get_serializer_fields(view) if only_serializer else {}
        excluded = self.as_tuple(getattr(view, "filter_exclude_fields", ()))
        conditions = Q()

        for index, (key, values) in enumerate(request.query_params.lists()):
            if key in self.RESERVED or key.startswith("_"):
                continue

            orm_key = (
                self.map_serializer_key(key, serializer_fields, queryset)
                if only_serializer
                else key
            )

            if not orm_key:
                continue

            if self.is_excluded(key, excluded) or self.is_excluded(orm_key, excluded):
                continue

            lhs, lookup, output_field = self.split_lookup(queryset, orm_key)
            is_json = isinstance(output_field, models.JSONField)

            cast_text = (
                lookup in self.TEXT_LOOKUPS
                and not isinstance(output_field, (models.CharField, models.TextField))
                and not (lookup == "contains" and is_json)
            )

            candidate = queryset
            filter_key = orm_key

            if cast_text:
                alias = self.get_unique_alias(candidate, f"_uf_text_{index}")

                try:
                    candidate = candidate.alias(
                        **{alias: Cast(F(lhs), output_field=models.TextField())}
                    )

                    filter_key = f"{alias}__{lookup}"

                except self.IGNORE_ERRORS:
                    continue

            param_condition = Q()

            for raw_value in values:
                try:
                    value = self.prepare_value(
                        raw_value,
                        lookup,
                        is_json and not cast_text,
                        output_field,
                    )

                    candidate.filter(**{filter_key: value})
                    param_condition |= Q(**{filter_key: value})

                except self.IGNORE_ERRORS:
                    continue

            if param_condition.children:
                queryset = candidate
                conditions &= param_condition

        return queryset.filter(conditions) if conditions.children else queryset

    def apply_ordering(self, request, queryset, view):
        ordering = request.query_params.get("ordering")

        if not ordering:
            return queryset

        only_serializer = self.get_only_serializer_setting(view, "ordering")
        serializer_fields = self.get_serializer_fields(view) if only_serializer else {}

        excluded = self.as_tuple(
            getattr(view, "filter_exclude_fields", ())
        ) + self.as_tuple(getattr(view, "ordering_exclude_fields", ()))

        valid_ordering = []

        for term in ordering.split(","):
            term = term.strip()

            if not term:
                continue

            descending = term.startswith("-")
            key = term[1:] if descending else term

            orm_key = (
                self.map_serializer_key(key, serializer_fields, queryset)
                if only_serializer
                else key
            )

            if not orm_key:
                continue

            if self.is_excluded(key, excluded):
                continue

            if self.is_excluded(orm_key, excluded):
                continue

            ordering_term = f"-{orm_key}" if descending else orm_key

            try:
                queryset.order_by(ordering_term)
                valid_ordering.append(ordering_term)

            except self.IGNORE_ERRORS:
                continue

        if not valid_ordering:
            return queryset

        try:
            return queryset.order_by(*valid_ordering)
        except self.IGNORE_ERRORS:
            return queryset

    @staticmethod
    def get_output_field(queryset, path):
        try:
            expression = queryset.query.resolve_ref(path)
            return expression.output_field

        except (FieldError, FieldDoesNotExist, AttributeError, TypeError):
            return None

    def split_lookup(self, queryset, key):
        if "__" not in key:
            return key, None, self.get_output_field(queryset, key)

        lhs, possible_lookup = key.rsplit("__", 1)
        output_field = self.get_output_field(queryset, lhs)

        if output_field is not None:
            try:
                if output_field.get_lookup(possible_lookup):
                    return lhs, possible_lookup, output_field
            except (AttributeError, TypeError):
                pass

        return key, None, self.get_output_field(queryset, key)

    @staticmethod
    def get_serializer_fields(view):
        try:
            serializer = view.get_serializer()
        except (AttributeError, AssertionError, NotImplementedError):
            try:
                serializer_class = view.get_serializer_class()
                serializer = serializer_class()
            except (AttributeError, AssertionError, NotImplementedError):
                return {}

        result = {}

        def collect(current, alias_prefix="", source_prefix=""):
            if not hasattr(current, "fields"):
                child = getattr(current, "child", None)

                if child is not None:
                    collect(child, alias_prefix, source_prefix)

                return

            for name, field in current.fields.items():
                if getattr(field, "write_only", False):
                    continue

                if field.__class__.__name__ == "HiddenField":
                    continue

                source = getattr(field, "source", None) or name

                if source == "*":
                    continue

                alias = "__".join(filter(None, (alias_prefix, name)))

                target = "__".join(
                    filter(None, (source_prefix, source.replace(".", "__")))
                )

                child = getattr(field, "child", field)

                if hasattr(child, "fields"):
                    collect(child, alias, target)
                else:
                    result[alias] = target

        collect(serializer)

        return result

    def map_serializer_key(self, key, serializer_fields, queryset):
        if key in serializer_fields:
            return serializer_fields[key]

        for alias in sorted(serializer_fields, key=len, reverse=True):
            if not key.startswith(alias + "__"):
                continue

            suffix = key[len(alias) + 2 :]
            target = serializer_fields[alias]
            output_field = self.get_output_field(queryset, target)

            if isinstance(output_field, models.JSONField):
                return f"{target}__{suffix}"

            if getattr(output_field, "is_relation", False):
                first = suffix.split("__", 1)[0]

                try:
                    if not output_field.get_lookup(
                        first
                    ) and not output_field.get_transform(first):
                        return None

                except (AttributeError, TypeError):
                    return None

            return f"{target}__{suffix}"

        return None

    def get_schema_operation_parameters(self, view):
        return []

    @staticmethod
    def prepare_value(value, lookup, is_json, field):
        if lookup == "isnull":
            normalized = value.lower()

            if normalized not in {"true", "false", "1", "0"}:
                raise ValueError("Invalid boolean value")

            return normalized in {"true", "1"}

        def convert(item):

            if is_json:
                try:
                    return json.loads(item)
                except (ValueError, TypeError):
                    pass

            if isinstance(field, models.BooleanField):
                normalized = item.lower()

                if normalized in {"true", "false", "1", "0"}:
                    return normalized in {"true", "1"}

            return item

        if lookup in {"in", "range"}:
            values = value.split(",")

            if lookup == "range" and len(values) != 2:
                raise ValueError("Range requires two values")

            return [convert(item) for item in values]

        return convert(value)

    @staticmethod
    def get_unique_alias(queryset, base):
        used = set(queryset.query.annotations)

        used.update(
            field.name
            for field in queryset.model._meta.get_fields()
            if getattr(field, "name", None)
        )

        alias = base

        while alias in used:
            alias += "_"

        return alias

    @staticmethod
    def as_tuple(value):
        if not value:
            return ()

        if isinstance(value, str):
            return (value,)

        return tuple(value)

    @staticmethod
    def is_excluded(path, excluded):
        return any(path == item or path.startswith(item + "__") for item in excluded)

    @staticmethod
    def get_only_serializer_setting(view, purpose):
        specific = getattr(view, f"{purpose}_only_serializer_fields", None)

        if specific is not None:
            return specific

        if purpose == "ordering":
            common = getattr(view, "filter_only_serializer_fields", None)

            if common is not None:
                return common

        return getattr(settings, "AUTO_FILTER_ONLY_SERIALIZER_FIELDS", True)
