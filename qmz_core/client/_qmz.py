"""Client of the QMZ API."""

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

import typing as t

from typing_extensions import Self

from qmz_core.client._context import use_client
from qmz_core.client.api._auth.bearer import BearerAuth
from qmz_core.client.api._auth.expiry import ApiKeyExpiryWatcher
from qmz_core.client.api._http import (
    APIClient,
    StorageClient,
    convert_to_httpx_verify,
    convert_to_websocket_ssl,
)
from qmz_core.client.api.resources import ApiKeys, Files, Jobs, Problems
from qmz_core.client.config import ConfigLike, QMZConfig, load_config

if t.TYPE_CHECKING:
    from contextlib import AbstractContextManager
    from types import TracebackType

    import httpx

    from qmz_core.api_keys import ApiKey
    from qmz_core.files import File
    from qmz_core.jobs import Job
    from qmz_core.problems import Problem


class Qmz:
    """Client of the QMZ API.

    The client reads the URL, the credential and the TLS setting from its
    `config` and follows later changes to them. It sends the credential to the
    configured URL only.

    Entering the client with ``with`` makes it the current client, as
    `use_client` does. Leaving the block restores the previous
    client and closes this one.

    A subclass sets `config_class` to read other environment variables.

    Example:
        >>> with Qmz() as client:  # reads QMZ_TOKEN and QMZ_API_URL
        ...     problem = client.problems.create('max-cut')
        ...     file = client.files.upload(bqm, problem_id=problem.id)

    Attributes:
        config: The options of the client.
        problems: The problems of the user.
        files: The files of the user.
        jobs: The jobs of the user.
        api_keys: The API key that the client authenticates with.

    """

    config_class: t.ClassVar[type[QMZConfig]] = QMZConfig
    """The class of the config that the client creates when it is given none."""

    def __init__(
        self,
        config: QMZConfig | ConfigLike | None = None,
        *,
        transport: httpx.BaseTransport | None = None,
        **options: t.Any,  # noqa: ANN401
    ) -> None:
        """Create a client.

        The client loads its config and follows later changes to ``url`` and
        ``ssl_context``. `close` releases the client.

        Args:
            config: A `QMZConfig`, or a source that `load_config` reads with
                `config_class`. By default the client reads the environment.
            transport: httpx transport that sends the requests of the client,
                such as an ``httpx.MockTransport`` in tests. By default the
                client connects to the network. ``ssl_context`` does not apply
                to a given transport.
            **options: Options of `QMZConfig`, such as ``token`` or ``url``.
                They override ``config`` when it is a source.

        Raises:
            TypeError: ``options`` holds a name that is not an option of the config.
                ``config`` is a `QMZConfig` and ``options`` is not empty.
                ``config`` has an unsupported type.
            FileNotFoundError: ``config`` is a path and neither the ``.py`` nor
                the ``.json`` file with its base name exists. ``ssl_context`` is
                the path of a CA file that does not exist.
            ValueError: The URL is not a base URL. The API key from ``options``,
                the config source or the environment is damaged.

        """
        self.config = self._make_config(config, options)
        self._auth = BearerAuth(self.config)
        self._expiry_watcher = ApiKeyExpiryWatcher(self._auth, self.config)
        self._transport = transport
        self._closed = False
        self._used_contexts: list[AbstractContextManager[Qmz]] = []
        self._open_connections()
        self.config.observe(self._follow_url, names='url')
        self.config.observe(self._follow_ssl_context, names='ssl_context')
        # Imported here because the modules of the objects import this package.
        from qmz_core.api_keys import ApiKey  # noqa: PLC0415
        from qmz_core.files import File  # noqa: PLC0415
        from qmz_core.jobs import Job  # noqa: PLC0415
        from qmz_core.problems import Problem  # noqa: PLC0415

        self.problems: Problems[Problem] = Problems(self, Problem)
        self.files: Files[File] = Files(self, File)
        self.jobs: Jobs[Job] = Jobs(self, Job)
        self.api_keys: ApiKeys[ApiKey] = ApiKeys(self, ApiKey)

    def _make_config(
        self, config: QMZConfig | ConfigLike | None, options: dict[str, t.Any],
    ) -> QMZConfig:
        if isinstance(config, QMZConfig):
            if options:
                msg = ('Pass options either in a QMZConfig or as keyword '
                       'arguments, not both.')
                raise TypeError(msg)
            return config
        config = load_config(config, config_class=self.config_class)
        known = config.class_traits(config=True)
        for name, value in options.items():
            if name not in known:
                msg = f'{name!r} is not an option of {type(config).__name__}.'
                raise TypeError(msg)
            setattr(config, name, value)
        return config

    def _open_connections(self) -> None:
        verify = convert_to_httpx_verify(setting=self.config.ssl_context)
        self._http = APIClient(
            base_url=self.config.url,
            auth=self._auth,
            verify=verify,
            transport=self._transport,
            response_hooks=[self._expiry_watcher],
        )
        self._storage = StorageClient(verify=verify, transport=self._transport)

    def _follow_url(self, change: dict) -> None:
        self._http.base_url = change['new']

    def _follow_ssl_context(self, _change: dict) -> None:
        verify = convert_to_httpx_verify(setting=self.config.ssl_context)
        if self._transport is not None:
            # The given transport holds its own TLS setting and stays open.
            self._http.websocket_ssl = convert_to_websocket_ssl(verify=verify)
            return
        # An httpx client cannot change its TLS setting after creation.
        self._http.close()
        self._storage.close()
        self._open_connections()

    def close(self) -> None:
        """Close the client and stop following its config.

        A second call does nothing.
        """
        if self._closed:
            return
        self._closed = True
        self.config.unobserve(self._follow_url, names='url')
        self.config.unobserve(self._follow_ssl_context, names='ssl_context')
        self._http.close()
        self._storage.close()

    def __enter__(self) -> Self:
        """Make this client the current client and return it."""
        used_context = use_client(self)
        used_context.__enter__()
        self._used_contexts.append(used_context)
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Restore the previous current client and close this client."""
        self._used_contexts.pop().__exit__(exc_type, exc, traceback)
        self.close()
