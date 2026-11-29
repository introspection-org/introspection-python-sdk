"""GenAI spans → an ATIF trajectory, from :mod:`introspection_transform`."""

from introspection_transform.projection import (
    AtifProjection,
    spans_to_atif,
)

__all__ = [
    "AtifProjection",
    "spans_to_atif",
]
