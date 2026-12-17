"""Options of a client of the QMZ API."""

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

from __future__ import annotations

import json
import logging
import os
import typing as t
from pathlib import Path
from urllib.parse import urlparse

from traitlets.config import Config, LoggingConfigurable
from traitlets.config.loader import (
    ConfigFileNotFound,
    DeferredConfigString,
    JSONFileConfigLoader,
    PyFileConfigLoader,
)
from traitlets.traitlets import (
    Bool,
    Instance,
    Int,
    List,
    Unicode,
    Union,
    default,
    validate,
)

from qmz_core.client.api._auth.key_format import check_api_key

_logger = logging.getLogger(__name__)


DEFAULT_URL = 'https://api.qmz.ai'
"""Base URL of the API when no environment variable sets one."""


def _read_first_env(names: t.Iterable[str]) -> str:
    """Return the first non-empty environment variable of ``names``, or ''."""
    for name in names:
        if value := os.environ.get(name):
            return value
    return ''


def _check_url(url: str) -> str:
    """Return `url` when it is a base URL, and raise ValueError otherwise."""
    parsed = urlparse(url)
    if not parsed.scheme or not parsed.netloc:
        msg = f'Invalid URL {url!r}. A base URL needs a scheme and a host.'
        raise ValueError(msg)
    if parsed.params or parsed.query or parsed.fragment:
        msg = (f'The URL {url!r} must not contain params, a query or a '
               'fragment.')
        raise ValueError(msg)
    return url


class QMZConfig(LoggingConfigurable):
    """Options of a client of the QMZ API.

    Every client holds its own instance. The client follows later changes to
    `url`, `token` and `ssl_context`.

    A subclass changes the class attributes to read its own environment
    variables. A client uses the subclass that is set as its ``config_class``.
    A config section named after `QMZConfig` also applies to a subclass.
    """

    name = 'qmz-api-sdk'
    """Name of the SDK. Generated config files state it. Its upper-case form
    with underscores is the prefix that `load_config_environ` reads."""

    url_env_vars: t.ClassVar[tuple[str, ...]] = ('QMZ_API_URL',)
    """Environment variables that set `url`. The first non-empty one wins."""

    token_env_vars: t.ClassVar[tuple[str, ...]] = ('QMZ_TOKEN',)
    """Environment variables that set `token`. The first non-empty one wins."""

    url = Unicode(
        default_value=DEFAULT_URL,
        config=True,
        help='Base URL for the QMZ API.',
    )

    token = Unicode(
        default_value='',
        allow_none=False,
        config=True,
        help=('API key that authenticates the requests to the QMZ API. '
              'It is sent to the configured URL only.'),
    )

    allow_insecure_transport = Bool(
        default_value=False,
        config=True,
        help=('Send the credential without TLS to a host other than this '
              'machine. By default a credential leaves this machine only '
              'over TLS.'),
    )

    api_key_expiry_warning_days = Int(
        default_value=14,
        config=True,
        help=('Days before the API key expires when the client starts to '
              'warn and log. Zero or more.'),
    )

    @default('url')
    def _default_url(self) -> str:
        # traitlets does not run the url validator on a default.
        return _check_url(_read_first_env(self.url_env_vars) or DEFAULT_URL)

    @default('token')
    def _default_token(self) -> str:
        # traitlets does not run the token validator on a default.
        return check_api_key(_read_first_env(self.token_env_vars))

    @default('multipart_upload_thread_count')
    def _default_multipart_upload_thread_count(self) -> int:
        # Uploads wait on the network, so the count exceeds the CPUs. This is
        # the default of ThreadPoolExecutor.
        return min(32, (os.cpu_count() or 1) + 4)

    multipart_upload_thread_count = Int(
        config=True,
        help=('Number of threads that upload the parts of a large file. '
              'The default is the number of CPUs plus 4, at most 32. One CPU '
              'is assumed when the number is unknown.'),
    )

    multipart_upload_chunk_size = Int(
        default_value=16 * 1024 * 1024,
        config=True,
        help='Size in bytes of each part of a large file. At least 16 MiB.',
    )

    max_single_upload_size = Int(
        default_value=32 * 1024 * 1024,
        config=True,
        help=('Maximum size in bytes of a file uploaded in one request. '
              'A larger file is uploaded in parts.'),
    )

    ssl_context = Union(
        (
            Instance('ssl.SSLContext'),
            Unicode(),
            Bool(),
        ),
        default_value=True,
        config=True,
        help=('TLS verification of the connections to the API. '
              'True uses the default CA bundle and False disables verification. '
              'An ssl.SSLContext or the path of a CA file or directory selects '
              'custom certificates.'),
    )

    @validate('url')
    def _validate_url(self, proposal: dict) -> str:
        """Refuse a URL that is not a base URL."""
        return _check_url(proposal['value'])

    @validate('token')
    def _validate_token(self, proposal: dict) -> str:
        """Refuse a damaged API key of the current format."""
        return check_api_key(proposal['value'])

    @validate('api_key_expiry_warning_days')
    def _validate_api_key_expiry_warning_days(self, proposal: dict) -> int:
        """Refuse a negative number of days."""
        days = proposal['value']
        if days < 0:
            msg = f'api_key_expiry_warning_days must be zero or more. It is {days}.'
            raise ValueError(msg)
        return days

    @validate('multipart_upload_chunk_size')
    def _validate_multipart_upload_chunk_size(self, proposal: dict) -> int:
        """Refuse a part size below 16 MiB."""
        chunk_size = proposal['value']
        # The API refuses smaller parts.
        if chunk_size < 16 * 1024 * 1024:
            msg = (f'multipart_upload_chunk_size must be at least 16 MiB. '
                   f'It is {chunk_size} bytes.')
            raise ValueError(msg)
        return chunk_size

    raise_config_file_errors = Bool(
        default_value=True,
        help=('Raise the error of a config file that fails to load. '
              'When it is False the error is logged and the file is skipped.'),
    )

    _loaded_config_files: List[str] = List()

    python_config_loader_class = PyFileConfigLoader
    json_config_loader_class = JSONFileConfigLoader

    def load_config_environ(self) -> None:
        """Load options from the environment variables that start with the SDK prefix.

        The prefix is `name` in upper case with underscores. A variable is named
        ``PREFIX__option`` with two underscores before the option name. Each
        further ``__`` part names a nested section of the class section. The
        option name is case sensitive.

        Raises:
            ValueError: A variable starts with the prefix and does not have the
                form ``PREFIX__option`` or ``PREFIX__section__option``.

        """
        prefix = self.name.upper().replace('-', '_')
        new_config = Config()

        self.log.debug('Reading environment variables with prefix "%s"', prefix)

        for name, value in os.environ.items():
            if name.startswith(prefix):
                # Log only the name. The value may be the API key.
                self.log.debug('Reading environment variable "%s"', name)
                parts = name.split('__')
                if len(parts) < 2 or parts[0] != prefix or not all(parts[1:]):  # noqa: PLR2004
                    msg = (f'Environment variable {name} starts with {prefix} '
                           f'but does not have the form {prefix}__<option> or '
                           f'{prefix}__<section>__<option>.')
                    raise ValueError(msg)
                _, *path, key = parts
                section = new_config[type(self).__name__]
                for part in path:
                    section = section[part]
                setattr(section, key, DeferredConfigString(value))
        self.update_config(new_config)

    def load_config_file(
        self, filename: str, path: str | t.Sequence[str | None] | None = None,
    ) -> None:
        """Load options from the Python and JSON config files with one base name.

        When both files exist the JSON file wins. A missing file is skipped. The
        error of a file that fails to load propagates. When
        ``raise_config_file_errors`` is False the error is logged and the file
        is skipped.

        Args:
            filename: Name of the config file. Its extension is ignored, and both
                the ``.py`` and the ``.json`` file are read.
            path: Directory or directories to search. Defaults to the working
                directory.

        """
        filename, _ext = os.path.splitext(filename)  # noqa: PTH122
        new_config = Config()
        for config, fname in self._load_config_files(
            filename,
            path=path,
            raise_config_file_errors=self.raise_config_file_errors,
        ):
            new_config.merge(config)
            if fname not in self._loaded_config_files:
                self._loaded_config_files.append(fname)
        self.update_config(new_config)

    @classmethod
    def _load_config_files(
        cls,
        basefilename: str,
        path: str | t.Sequence[str | None] | None,
        *,
        raise_config_file_errors: bool = True,
    ) -> t.Generator[t.Any, None, None]:
        """Yield the config and the full name of each Python and JSON file found.

        Args:
            basefilename: Name of the config file without its extension.
            path: Directory or directories to search, in descending priority.
            raise_config_file_errors: Raise the error of a file that fails to
                load. When it is False the error is logged and the file is
                skipped.

        """
        if isinstance(path, str) or path is None:
            path = [path]
        # Yield the lowest priority first. The caller merges in order and the
        # last merge wins.
        for current in reversed(path):
            pyloader = cls.python_config_loader_class(
                basefilename + '.py', path=current,
            )
            _logger.debug('Looking for %s in %s', basefilename, current or Path.cwd())
            jsonloader = cls.json_config_loader_class(
                basefilename + '.json', path=current,
            )
            earlier_configs: list[t.Any] = []
            earlier_filenames: list[str] = []
            for loader in [pyloader, jsonloader]:
                if config := cls.__load_config(
                    loader,
                    basefilename,
                    raise_config_file_errors=raise_config_file_errors,
                ):
                    for filename, earlier_config in zip(
                        earlier_filenames, earlier_configs,
                    ):
                        collisions = earlier_config.collisions(config)
                        if collisions:
                            # Log option names only. A value may be the token.
                            options = {
                                section: sorted(values)
                                for section, values in collisions.items()
                            }
                            _logger.warning(
                                'Collisions detected in {0} and {1} config files.'  # noqa: G001, UP032
                                ' {1} has higher priority for these options.'
                                '\n{2}'.format(
                                    filename,
                                    loader.full_filename,
                                    json.dumps(options, indent=2),
                                ),
                            )
                    yield (config, loader.full_filename)
                    earlier_configs.append(config)
                    earlier_filenames.append(loader.full_filename)

    @staticmethod
    def __load_config(
        loader: JSONFileConfigLoader | PyFileConfigLoader,
        basefilename: str,
        *,
        raise_config_file_errors: bool,
    ) -> Config | None:
        """Return the config that ``loader`` loads, or None.

        A missing file gives None. With ``raise_config_file_errors`` set any
        other error propagates. Without it the error is logged and None is
        returned.
        """
        try:
            config = loader.load_config()
        except ConfigFileNotFound:
            return None
        except Exception:
            # full_filename is empty when the error comes before the file is found.
            filename = loader.full_filename or basefilename
            if raise_config_file_errors:
                raise
            _logger.error(  # noqa: G201
                'Exception while loading config file %s',
                filename,
                exc_info=True,
            )
            return None
        _logger.debug('Loaded config file: %s', loader.full_filename)
        return config
