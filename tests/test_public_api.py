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

"""Atomic tests for the public API of qmz_core."""

import importlib
import importlib.metadata

import pytest

import qmz_core

# The import paths that keep their names between releases.
STABLE_MODULES = [
    'qmz_core',
    'qmz_core.api_keys',
    'qmz_core.backends',
    'qmz_core.client',
    'qmz_core.client.config',
    'qmz_core.errors',
    'qmz_core.files',
    'qmz_core.jobs',
    'qmz_core.problems',
    'qmz_core.solvers',
    'qmz_core.types',
]

# Documented modules whose import paths may change between releases.
CHANGEABLE_MODULES = [
    'qmz_core.client.api.resources',
]


def test_version_matches_the_installed_metadata():
    assert qmz_core.__version__ == importlib.metadata.version('qmz_core')


@pytest.mark.parametrize('module_name', STABLE_MODULES + CHANGEABLE_MODULES)
def test_every_exported_name_exists_and_is_public(module_name):
    module = importlib.import_module(module_name)
    for name in module.__all__:
        assert hasattr(module, name), name
        assert not name.startswith('_'), name


@pytest.mark.parametrize(
    'module_name',
    [
        'qmz_core.auth',
        'qmz_core.base',
        'qmz_core.client.api.auth',
        'qmz_core.client.api.http',
        'qmz_core.client.api.resources.base',
        'qmz_core.client.config.api_config',
        'qmz_core.client.config.loading',
        'qmz_core.client.context',
        'qmz_core.client.mixin',
        'qmz_core.client.qmz',
        'qmz_core.types.base',
        'qmz_core.config',
        'qmz_core.credentials',
        'qmz_core.http',
        'qmz_core.objects',
        'qmz_core.resources',
    ],
)
def test_module_path_does_not_exist(module_name):
    with pytest.raises(ModuleNotFoundError):
        importlib.import_module(module_name)


@pytest.mark.parametrize(
    ('module_name', 'name'),
    [
        ('qmz_core.client', 'QmzAPIClientMixin'),
        ('qmz_core.client.api.resources', 'APIResource'),
        ('qmz_core.client.api.resources', 'ResourceClient'),
        ('qmz_core.client.config', 'DEFAULT_URL'),
        ('qmz_core.types', 'IdentifiedModel'),
        ('qmz_core.types', 'QmzModel'),
    ],
)
def test_internal_name_is_not_exported(module_name, name):
    module = importlib.import_module(module_name)
    assert not hasattr(module, name)


@pytest.mark.parametrize('name', ['auth', 'http', 'storage'])
def test_client_hides_its_connections(client, name):
    assert not hasattr(client, name)


@pytest.mark.parametrize('module_name', ['qmz_core', 'qmz_core.client.config'])
def test_config_class_is_exported_only_as_qmzconfig(module_name):
    module = importlib.import_module(module_name)
    assert 'QMZConfig' in module.__all__
    assert not hasattr(module, 'APIConfig')
