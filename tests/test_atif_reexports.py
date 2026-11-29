"""The SDK's ATIF and GenAI modules re-export ``introspection_transform``."""

from __future__ import annotations

import importlib
from types import ModuleType

import introspection_transform.genai
import introspection_transform.genai_span
import introspection_transform.messages
import introspection_transform.projection
import introspection_transform.trajectory
import pytest

MOVED = [
    ("introspection_sdk.atif", introspection_transform.projection),
    ("introspection_sdk.atif_messages", introspection_transform.messages),
    ("introspection_sdk.schemas.atif", introspection_transform.trajectory),
    ("introspection_sdk.schemas.genai", introspection_transform.genai),
    (
        "introspection_sdk.schemas.genai_span",
        introspection_transform.genai_span,
    ),
]


@pytest.mark.parametrize(("name", "source"), MOVED)
def test_each_public_name_is_the_package_object(
    name: str, source: ModuleType
) -> None:
    module = importlib.import_module(name)
    assert sorted(module.__all__) == sorted(source.__all__)
    for attribute in source.__all__:
        assert getattr(module, attribute) is getattr(source, attribute)


def test_annotation_state_is_the_package_object() -> None:
    from introspection_transform.annotations import AnnotationState

    from introspection_sdk.schemas import AnnotationState as Reexported

    assert Reexported is AnnotationState
