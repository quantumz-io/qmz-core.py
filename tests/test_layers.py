# Copyright 2025-2026 QUANTUMZ.IO sp. z o.o.
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Tests that each module imports only from its own layer or lower layers."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

import qmz_core

PACKAGE = 'qmz_core'
PACKAGE_DIR = Path(qmz_core.__file__).parent

# From the lowest layer to the highest. A module belongs to the layer of its
# longest prefix. The package itself is the highest layer.
LAYERS = [
    (f'{PACKAGE}.types', f'{PACKAGE}.errors', f'{PACKAGE}._version'),
    (f'{PACKAGE}.client.api._http', f'{PACKAGE}.client.api._auth'),
    (f'{PACKAGE}.client.api',),
    (f'{PACKAGE}.client.config', f'{PACKAGE}.client._context'),
    (f'{PACKAGE}.client',),
    (
        f'{PACKAGE}.api_keys',
        f'{PACKAGE}.files',
        f'{PACKAGE}.jobs',
        f'{PACKAGE}.problems',
    ),
    (f'{PACKAGE}.backends', f'{PACKAGE}.solvers'),
]

EXPECTED_UPWARD_IMPORTS = {
    # The default client is created on first use.
    (f'{PACKAGE}.client._context', f'{PACKAGE}.client._qmz'),
    # `Qmz` gives the classes of the objects to its resources. It imports them
    # when a client is created, because their modules import the client package.
    (f'{PACKAGE}.client._qmz', f'{PACKAGE}.api_keys'),
    (f'{PACKAGE}.client._qmz', f'{PACKAGE}.files'),
    (f'{PACKAGE}.client._qmz', f'{PACKAGE}.jobs'),
    (f'{PACKAGE}.client._qmz', f'{PACKAGE}.problems'),
}


def get_layer(module: str) -> int:
    """Return the index of the layer of ``module``.

    Raises:
        LookupError: No layer lists ``module`` or a package that holds it.

    """
    if module == PACKAGE:
        return len(LAYERS)
    matches = [
        (len(prefix), index)
        for index, prefixes in enumerate(LAYERS)
        for prefix in prefixes
        if module == prefix or module.startswith(prefix + '.')
    ]
    if not matches:
        msg = f'{module} belongs to no layer. Add it to LAYERS.'
        raise LookupError(msg)
    return max(matches)[1]


def is_type_checking_block(node: ast.AST) -> bool:
    if not isinstance(node, ast.If):
        return False
    test = node.test
    name = test.attr if isinstance(test, ast.Attribute) else getattr(test, 'id', None)
    return name == 'TYPE_CHECKING'


def list_runtime_imports(tree: ast.AST) -> list[str]:
    """Return the package modules that ``tree`` imports outside type checking.

    Imports inside functions count. A name imported from a package counts as
    the package.
    """
    modules = []
    pending = [tree]
    while pending:
        node = pending.pop()
        if is_type_checking_block(node):
            pending.extend(node.orelse)
            continue
        if isinstance(node, ast.ImportFrom) and node.module:
            modules.append(node.module)
        elif isinstance(node, ast.Import):
            modules.extend(alias.name for alias in node.names)
        pending.extend(ast.iter_child_nodes(node))
    return [
        module for module in modules
        if module == PACKAGE or module.startswith(PACKAGE + '.')
    ]


def list_modules() -> dict[str, Path]:
    """Return the path of every module of the package."""
    modules = {}
    for path in sorted(PACKAGE_DIR.rglob('*.py')):
        parts = path.relative_to(PACKAGE_DIR).with_suffix('').parts
        if parts[-1] == '__init__':
            parts = parts[:-1]
        modules['.'.join((PACKAGE, *parts))] = path
    return modules


def find_upward_imports() -> set[tuple[str, str]]:
    upward = set()
    for module, path in list_modules().items():
        tree = ast.parse(path.read_text(encoding='utf-8'))
        for imported in list_runtime_imports(tree):
            if get_layer(imported) > get_layer(module):
                upward.add((module, imported))
    return upward


def test_modules_import_only_from_their_layer_or_below():
    assert find_upward_imports() == EXPECTED_UPWARD_IMPORTS


def test_type_checking_imports_are_not_runtime_imports():
    tree = ast.parse(
        'import typing as t\n'
        'from qmz_core.types import Job\n'
        'if t.TYPE_CHECKING:\n'
        '    from qmz_core.client import Qmz\n'
        'def create():\n'
        '    from qmz_core.jobs import Job\n',
    )
    assert sorted(list_runtime_imports(tree)) == [
        'qmz_core.jobs', 'qmz_core.types',
    ]


def test_a_module_belongs_to_the_layer_of_its_longest_prefix():
    assert get_layer('qmz_core.client.api._auth.bearer') == 1
    assert get_layer('qmz_core.client.api.resources.jobs.resource') == 2
    assert get_layer('qmz_core.client._context') == 3
    assert get_layer('qmz_core.client._mixin') == 4
    assert get_layer('qmz_core.client._qmz') == 4
    assert get_layer('qmz_core.api_keys') == 5
    assert get_layer('qmz_core') == len(LAYERS)


def test_a_module_that_no_layer_lists_is_rejected():
    with pytest.raises(LookupError, match='belongs to no layer'):
        get_layer('qmz_core.unlisted')
