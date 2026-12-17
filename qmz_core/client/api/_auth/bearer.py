"""Bearer credential of the requests to the API."""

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

import httpx

from qmz_core.client.api._auth._urls import LOOPBACK_HOSTS, get_origin
from qmz_core.client.api._auth.access_token import get_context_access_token

if t.TYPE_CHECKING:
    from qmz_core.client.config import QMZConfig

AUTHORIZATION_HEADER = 'Authorization'


class BearerAuth(httpx.Auth):
    """Adds the credential of a config to the requests that go to its URL.

    The credential is the access token of `use_access_token` when one is set,
    and the API key of the config otherwise. It goes to the scheme, host and
    port of the configured URL only. A request to any other origin carries
    none, and httpx drops it from a redirect that leaves the API. Without TLS
    the credential is sent to this machine only, unless
    `QMZConfig.allow_insecure_transport` is set.
    """

    def __init__(self, config: QMZConfig) -> None:
        """Create the authentication that reads the credential from ``config``."""
        self._config = config

    def get_credential(self) -> str:
        """Return the context access token, or else the configured API key.

        The result is empty when neither is set.
        """
        return get_context_access_token() or self._config.token

    def is_api_origin(self, url: httpx.URL | str) -> bool:
        """Whether ``url`` has the origin of the configured URL."""
        return get_origin(url) == get_origin(self._config.url)

    def check_transport(self, url: httpx.URL) -> None:
        """Refuse to send a credential to ``url`` without transport security.

        A URL is secure when its scheme is https or wss or its host is this
        machine.

        Raises:
            ValueError: The scheme of ``url`` is neither https nor wss, its host
                is another machine, and `QMZConfig.allow_insecure_transport` is
                not set.

        """
        if url.scheme in ('https', 'wss') or url.host in LOOPBACK_HOSTS:
            return
        if self._config.allow_insecure_transport:
            return
        msg = (
            f'Refusing to send the credential to {url.scheme}://{url.host} '
            'without TLS. Use an https URL, or set allow_insecure_transport '
            'in the configuration when the network is trusted.'
        )
        raise ValueError(msg)

    def build_auth_headers(self, url: httpx.URL) -> dict[str, str]:
        """Return the credential header for a connection to the API at ``url``.

        Raises:
            ValueError: No API key is configured and no access token is set,
                or `check_transport` refuses ``url``.

        """
        credential = self.get_credential()
        if not credential:
            msg = ('No credentials configured. Set the API key in the ``token`` '
                   'option of the configuration or wrap the call in '
                   '`use_access_token`.')
            raise ValueError(msg)
        self.check_transport(url)
        return {AUTHORIZATION_HEADER: f'Bearer {credential}'}

    def auth_flow(
        self, request: httpx.Request,
    ) -> t.Generator[httpx.Request, httpx.Response, None]:
        """Add the credential to ``request`` when it goes to the API.

        A request to another origin passes unchanged.

        Raises:
            ValueError: The request goes to the API and `build_auth_headers`
                refuses it.

        """
        if self.is_api_origin(request.url):
            request.headers.update(self.build_auth_headers(request.url))
        yield request
