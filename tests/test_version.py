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

"""Tests for the package version fallback."""

import importlib.abc
import importlib.util
import sys

import pytest

import qmz_core


def load_package_copy():
    spec = importlib.util.spec_from_file_location('_qmz_core_copy', qmz_core.__file__)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FailingVersionFinder(importlib.abc.MetaPathFinder):
    """Raise ``error`` on the import of ``qmz_core._version``."""

    def __init__(self, error):
        self.error = error

    def find_spec(self, fullname, path, target=None):
        if fullname == 'qmz_core._version':
            raise self.error


def test_missing_version_module_warns_and_uses_default(monkeypatch):
    monkeypatch.setitem(sys.modules, 'qmz_core._version', None)

    with pytest.warns(ImportWarning, match='_version module not found'):
        module = load_package_copy()

    assert module.__version__ == '0.0.0+unknown'


@pytest.mark.parametrize(
    'error',
    [
        ImportError('broken _version'),
        ModuleNotFoundError('broken _version', name='missing_dependency'),
    ],
)
def test_import_error_inside_version_module_propagates(monkeypatch, error):
    monkeypatch.delitem(sys.modules, 'qmz_core._version', raising=False)
    monkeypatch.setattr(sys, 'meta_path', [FailingVersionFinder(error), *sys.meta_path])

    with pytest.raises(ImportError, match='broken _version'):
        load_package_copy()
