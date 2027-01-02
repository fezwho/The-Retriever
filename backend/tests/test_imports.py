import pytest

from app.imports import import_graph


def targets(files: dict[str, str], path: str) -> list[str]:
    return [target for source, target in import_graph(files) if source == path]


PACKAGE = {"pkg/__init__.py": "", "pkg/models.py": "", "pkg/sub/__init__.py": "", "pkg/sub/deep.py": ""}


@pytest.mark.parametrize(
    ("statement", "expected"),
    [
        ("import pkg.models as m", ["pkg/models.py"]),
        ("from pkg.models import A, B", ["pkg/models.py"]),
        ("from . import models", ["pkg/models.py"]),
        ("from .models import (\n    A,\n    B as C,\n)", ["pkg/models.py"]),
        ("from .sub import deep, other", ["pkg/sub/__init__.py", "pkg/sub/deep.py"]),
        ("from pkg import *", ["pkg/__init__.py"]),
        ("def f():\n    from .models import A", ["pkg/models.py"]),
        ("import os, requests", []),
        ("from .... import models", []),
        ("text = 'import pkg.models'", []),
    ],
)
def test_python_imports(statement, expected):
    assert targets({**PACKAGE, "pkg/main.py": statement}, "pkg/main.py") == expected


def test_relative_import_climbs_folders():
    assert targets({**PACKAGE, "pkg/sub/deep.py": "from ..models import A"}, "pkg/sub/deep.py") == ["pkg/models.py"]


def test_a_source_folder_is_found_from_tests():
    files = {"src/lib/__init__.py": "", "src/lib/a.py": "", "tests/test_a.py": "from lib.a import x"}
    assert targets(files, "tests/test_a.py") == ["src/lib/a.py"]


def test_an_ambiguous_module_gives_no_edge():
    files = {"one/lib/__init__.py": "", "two/lib/__init__.py": "", "tests/test_a.py": "import lib"}
    assert targets(files, "tests/test_a.py") == []


@pytest.mark.parametrize(
    ("statement", "expected"),
    [
        ("import { a } from './a'", ["web/a.ts"]),
        ("import type { A } from './a.js'", ["web/a.ts"]),
        ("export * from './lib'", ["web/lib/index.tsx"]),
        ("const a = await import('./a')", ["web/a.ts"]),
        ("const a = require('./a')", ["web/a.ts"]),
        ("import './style.css'", []),
        ("import x from '../../outside'", []),
        ("import React from 'react'", []),
        ("load('./a')", []),
    ],
)
def test_typescript_imports(statement, expected):
    files = {"web/a.ts": "", "web/lib/index.tsx": "", "web/main.tsx": statement}
    assert targets(files, "web/main.tsx") == expected
