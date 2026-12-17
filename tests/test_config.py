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

"""Atomic tests for qmz_core.client.config."""

import os
import ssl
from pathlib import Path

import pytest
from traitlets.config import Config

from qmz_core.client.config import (
    QMZConfig,
    generate_py_config_file,
    load_config,
)
from qmz_core.client.config._config import DEFAULT_URL


class TestInstances:
    def test_instances_are_independent(self):
        first, second = QMZConfig(), QMZConfig()
        first.token = 'abc'
        assert second.token == ''


class TestDefaults:
    def test_url_defaults_to_the_platform(self):
        assert DEFAULT_URL == 'https://api.qmz.ai'
        assert QMZConfig().url == DEFAULT_URL

    def test_token_defaults_to_empty(self):
        assert QMZConfig().token == ''

    def test_upload_sizes_default_to_16_mib_parts_above_32_mib(self):
        config = QMZConfig()
        assert config.multipart_upload_chunk_size == 16 * 1024 * 1024
        assert config.max_single_upload_size == 32 * 1024 * 1024

    @pytest.mark.parametrize(
        ('cpus', 'threads'), [(2, 6), (28, 32), (64, 32), (None, 5)],
    )
    def test_thread_count_defaults_to_cpus_plus_4_at_most_32(
        self, monkeypatch, cpus, threads,
    ):
        monkeypatch.setattr(os, 'cpu_count', lambda: cpus)
        assert QMZConfig().multipart_upload_thread_count == threads

    def test_environment_sets_url_and_token(self, monkeypatch):
        monkeypatch.setenv('QMZ_API_URL', 'https://env.test')
        monkeypatch.setenv('QMZ_TOKEN', 'env-token')
        config = QMZConfig()
        assert config.url == 'https://env.test'
        assert config.token == 'env-token'

    def test_invalid_environment_url_raises(self, monkeypatch):
        monkeypatch.setenv('QMZ_API_URL', 'not-a-url')
        with pytest.raises(ValueError, match='Invalid URL'):
            _ = QMZConfig().url


class LegacyConfig(QMZConfig):
    name = 'legacy-api-sdk'
    url_env_vars = ('QMZ_API_URL', 'LEGACY_API_URL')
    token_env_vars = ('QMZ_TOKEN', 'LEGACY_TOKEN')


class TestConfigClass:
    def test_load_config_creates_the_config_class(self):
        assert type(load_config(config_class=LegacyConfig)) is LegacyConfig

    def test_non_config_class_raises(self):
        with pytest.raises(TypeError, match='subclass of QMZConfig'):
            load_config(config_class=dict)

    def test_extra_environment_variables_are_fallbacks(self, monkeypatch):
        monkeypatch.setenv('LEGACY_API_URL', 'https://legacy.test')
        monkeypatch.setenv('LEGACY_TOKEN', 'legacy-token')
        config = load_config(config_class=LegacyConfig)
        assert config.url == 'https://legacy.test'
        assert config.token == 'legacy-token'

    def test_first_environment_variable_wins(self, monkeypatch):
        monkeypatch.setenv('QMZ_TOKEN', 'new-token')
        monkeypatch.setenv('LEGACY_TOKEN', 'legacy-token')
        assert load_config(config_class=LegacyConfig).token == 'new-token'

    def test_both_section_names_configure_the_subclass(self):
        config = load_config(
            {'QMZConfig': {'token': 'from-base-section'}}, config_class=LegacyConfig,
        )
        assert config.token == 'from-base-section'
        config = load_config(
            {'LegacyConfig': {'token': 'from-own-section'}}, config_class=LegacyConfig,
        )
        assert config.token == 'from-own-section'

    def test_environ_prefix_follows_the_config_class(self, monkeypatch):
        monkeypatch.setenv('LEGACY_API_SDK__token', 'prefixed-token')
        config = LegacyConfig()
        config.load_config_environ()
        assert config.token == 'prefixed-token'

    def test_generated_file_uses_the_config_class_section(self, tmp_path):
        target = tmp_path / 'generated_config.py'
        generate_py_config_file(target, config_class=LegacyConfig)
        text = target.read_text()
        assert '# Configuration file for legacy-api-sdk.' in text
        assert 'c.LegacyConfig.token' in text


class TestValidation:
    def test_valid_url_is_accepted(self):
        config = QMZConfig()
        config.url = 'https://example.test:8443'
        assert config.url == 'https://example.test:8443'

    @pytest.mark.parametrize(
        'url',
        ['not-a-url', 'example.test', 'https://example.test/?q=1'],
    )
    def test_invalid_url_is_rejected(self, url):
        config = QMZConfig()
        with pytest.raises(ValueError, match='URL'):
            config.url = url

    def test_chunk_size_minimum_is_enforced(self):
        config = QMZConfig()
        with pytest.raises(ValueError, match='at least 16 MiB'):
            config.multipart_upload_chunk_size = 1024
        config.multipart_upload_chunk_size = 16 * 1024 * 1024

    def test_negative_expiry_warning_days_are_rejected(self):
        config = QMZConfig()
        with pytest.raises(ValueError, match='api_key_expiry_warning_days'):
            config.api_key_expiry_warning_days = -1
        config.api_key_expiry_warning_days = 0

    def test_ssl_context_accepts_bool_and_context(self):
        config = QMZConfig()
        config.ssl_context = False
        assert config.ssl_context is False
        context = ssl.create_default_context()
        config.ssl_context = context
        assert config.ssl_context is context


class TestLoadConfig:
    def test_traitlets_config_sets_the_token(self):
        c = Config()
        c.QMZConfig.token = 'from-config'
        assert load_config(c).token == 'from-config'

    def test_dict_sets_the_token(self):
        assert load_config({'QMZConfig': {'token': 'from-dict'}}).token == 'from-dict'

    def test_py_file_sets_the_token(self, tmp_path: Path):
        config_file = tmp_path / 'qmz_config.py'
        config_file.write_text(
            'c = get_config()  # noqa\n'
            "c.QMZConfig.token = 'from-file'\n",
        )
        assert load_config(str(config_file)).token == 'from-file'

    def test_json_file_sets_the_token(self, tmp_path: Path):
        config_file = tmp_path / 'qmz_config.json'
        config_file.write_text(
            '{"QMZConfig": {"token": "from-json"}}',
        )
        assert load_config(config_file).token == 'from-json'

    def test_none_reads_environment(self, monkeypatch):
        monkeypatch.setenv('QMZ_API_URL', 'https://env.test')
        monkeypatch.setenv('QMZ_TOKEN', 'env-token')
        config = load_config()
        assert config.url == 'https://env.test'
        assert config.token == 'env-token'

    def test_every_call_creates_a_new_config(self):
        assert load_config() is not load_config()

    def test_unsupported_type_raises(self):
        with pytest.raises(TypeError, match='Unsupported config type'):
            load_config(42)

    def test_load_config_environ_prefix(self, monkeypatch):
        monkeypatch.setenv('QMZ_API_SDK__token', 'prefixed-token')
        config = QMZConfig()
        config.load_config_environ()
        assert config.token == 'prefixed-token'

    def test_load_config_environ_nested_section(self, monkeypatch):
        monkeypatch.setenv('QMZ_API_SDK__SubSection__key', 'nested-value')
        config = QMZConfig()
        config.load_config_environ()
        nested = config.config['QMZConfig']['SubSection']['key']
        assert str(nested) == 'nested-value'

    @pytest.mark.parametrize('name', ['QMZ_API_SDK_VERSION', 'QMZ_API_SDK__'])
    def test_load_config_environ_malformed_name_raises(self, monkeypatch, name):
        monkeypatch.setenv(name, '1')
        config = QMZConfig()
        with pytest.raises(ValueError, match=f'{name}.*QMZ_API_SDK__<option>'):
            config.load_config_environ()

    def test_missing_config_file_raises(self, tmp_path):
        with pytest.raises(FileNotFoundError, match='qmz_config'):
            load_config(tmp_path / 'qmz_config.json')

    def test_loaded_config_file_is_logged(self, tmp_path, caplog):
        caplog.set_level('DEBUG', logger='qmz_core.client.config._config')
        (tmp_path / 'qmz_config.json').write_text('{}')
        load_config(tmp_path / 'qmz_config.json')
        assert any(
            'Loaded config file' in record.getMessage()
            for record in caplog.records
        )

    def test_py_and_json_collision_prefers_json(self, tmp_path, caplog):
        (tmp_path / 'qmz_config.py').write_text(
            'c = get_config()  # noqa\n'
            "c.QMZConfig.token = 'from-py'\n",
        )
        (tmp_path / 'qmz_config.json').write_text(
            '{"QMZConfig": {"token": "from-json"}}',
        )
        assert load_config(tmp_path / 'qmz_config.py').token == 'from-json'
        (collision,) = [
            record.getMessage() for record in caplog.records
            if 'Collisions detected' in record.getMessage()
        ]
        assert '"QMZConfig"' in collision
        assert '"token"' in collision
        assert 'from-py' not in collision
        assert 'from-json' not in collision

    def test_broken_config_file_is_logged_when_errors_are_off(self, tmp_path, caplog):
        (tmp_path / 'qmz_config.py').write_text('raise RuntimeError("boom")\n')
        config = QMZConfig()
        config.raise_config_file_errors = False
        config.load_config_file('qmz_config.py', path=str(tmp_path))
        assert any(
            'Exception while loading config file' in record.message
            for record in caplog.records
        )

    def test_broken_config_file_raises_by_default(self, tmp_path):
        (tmp_path / 'qmz_config.py').write_text('raise RuntimeError("boom")\n')
        with pytest.raises(RuntimeError, match='boom'):
            load_config(tmp_path / 'qmz_config.py')


class TestGenerateConfigFile:
    def test_writes_all_configurable_traits(self, tmp_path: Path):
        target = tmp_path / 'generated_config.py'
        generate_py_config_file(target)
        text = target.read_text()
        for trait in ('token', 'url', 'multipart_upload_chunk_size'):
            assert f'c.QMZConfig.{trait}' in text

    def test_environment_token_is_not_written(self, tmp_path: Path, monkeypatch):
        monkeypatch.setenv('QMZ_TOKEN', 'secret-token')
        target = tmp_path / 'generated_config.py'
        generate_py_config_file(target)
        assert 'secret-token' not in target.read_text()
