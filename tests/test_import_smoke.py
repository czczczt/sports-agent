import importlib
import pkgutil

import pytest

import app


def _module_names() -> list[str]:
    return sorted(m.name for m in pkgutil.walk_packages(app.__path__, "app."))


@pytest.mark.parametrize("name", _module_names())
def test_app_module_imports(name: str) -> None:
    importlib.import_module(name)
