"""A missing provider SDK names its extra (:mod:`introspection_transform.trainer.extras`)."""

from __future__ import annotations

from pathlib import Path

import pytest

from introspection_transform.trainer import ProviderExtraMissing
from introspection_transform.trainer.extras import require


def test_an_installed_module_is_imported() -> None:
    assert require("json", "none").dumps([]) == "[]"


def test_a_missing_sdk_names_the_extra() -> None:
    with pytest.raises(ProviderExtraMissing) as raised:
        require("introspection_no_such_sdk.sub", "tinker")
    assert isinstance(raised.value, ImportError)
    assert 'pip install "introspection-transform[tinker]"' in str(raised.value)


def test_a_missing_dependency_of_an_installed_sdk_propagates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    package = tmp_path / "introspection_broken_sdk"
    package.mkdir()
    (package / "__init__.py").write_text("import introspection_absent_dep\n")
    monkeypatch.syspath_prepend(str(tmp_path))
    with pytest.raises(ModuleNotFoundError) as raised:
        require("introspection_broken_sdk", "tinker")
    assert not isinstance(raised.value, ProviderExtraMissing)
    assert raised.value.name == "introspection_absent_dep"
