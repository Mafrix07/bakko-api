"""Champs de validation stricts."""

from __future__ import annotations

import uuid

from rest_framework import serializers


class StrictIntegerField(serializers.IntegerField):
    """Entier JSON uniquement : refuse 100.0, "100", true. L'argent est toujours un int."""

    default_error_messages = {"invalid": "integer_required"}

    def to_internal_value(self, data):
        if isinstance(data, bool) or not isinstance(data, int):
            self.fail("invalid")
        return super().to_internal_value(data)


class UUID4Field(serializers.UUIDField):
    default_error_messages = {"invalid": "uuid4_required"}

    def to_internal_value(self, data):
        value = super().to_internal_value(data)
        if not isinstance(value, uuid.UUID) or value.version != 4:
            self.fail("invalid")
        return value
