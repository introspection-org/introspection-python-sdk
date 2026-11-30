"""Imports a provider's SDK, naming the extra that installs it when it is missing."""

from __future__ import annotations

import importlib
from types import ModuleType

__all__ = ["ProviderExtraMissing", "require"]


class ProviderExtraMissing(ImportError):
    """The provider's SDK is not installed; its extra installs it."""


def require(module: str, extra: str) -> ModuleType:
    """``module``, imported.

    Raises:
        ProviderExtraMissing: ``module``'s package is not installed.
    """
    try:
        return importlib.import_module(module)
    except ModuleNotFoundError as error:
        if (error.name or "").split(".")[0] != module.split(".")[0]:
            raise
        raise ProviderExtraMissing(
            f"{module} is not installed; "
            f'pip install "introspection-transform[{extra}]"',
            name=module,
        ) from error
