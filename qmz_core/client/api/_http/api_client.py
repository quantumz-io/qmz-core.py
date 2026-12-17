"""HTTP requests and WebSockets to the API."""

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
from contextlib import contextmanager

import httpx
from websockets.exceptions import InvalidStatus

from qmz_core.client.api._http.status_errors import (
    build_status_error,
    raise_for_status,
)
from qmz_core.client.api._http.timeouts import DEFAULT_TIMEOUT
from qmz_core.client.api._http.transport.tls import convert_to_websocket_ssl
from qmz_core.client.api._http.transport.websocket import connect_with_credential

if t.TYPE_CHECKING:
    import ssl

    from websockets.http11 import Response
    from websockets.sync.client import ClientConnection

    from qmz_core.client.api._auth import BearerAuth


def _convert_handshake_response(
    response: Response, url: httpx.URL,
) -> httpx.Response:
    """Return the httpx form of a rejected WebSocket handshake response.

    ``Content-Encoding`` is dropped because websockets does not decode the body.
    """
    headers = [
        (name, value) for name, value in response.headers.raw_items()
        if name.lower() != 'content-encoding'
    ]
    return httpx.Response(
        response.status_code,
        headers=headers,
        content=response.body or b'',
        request=httpx.Request('GET', url),
    )


class APIClient:
    """HTTP and WebSocket connection to the API.

    Every request and every WebSocket carries the credential of ``auth``.
    Request paths are relative to `base_url`.

    Attributes:
        websocket_ssl: TLS context of the wss:// WebSockets. None uses the
            default context of websockets. That context verifies the
            certificate.

    """

    def __init__(
        self,
        *,
        base_url: str,
        auth: BearerAuth,
        verify: ssl.SSLContext | bool,
        transport: httpx.BaseTransport | None = None,
        response_hooks: t.Sequence[t.Callable[[httpx.Response], None]] = (),
    ) -> None:
        """Open the HTTP connection pool.

        Args:
            base_url: The URL that request paths are relative to.
            auth: Adds the credential to the requests.
            verify: TLS setting of the HTTP requests and the WebSockets.
            transport: httpx transport of the HTTP requests. By default httpx
                opens its own network connections.
            response_hooks: Called with every HTTP response.

        """
        self._auth = auth
        self._http = httpx.Client(
            base_url=base_url,
            auth=auth,
            verify=verify,
            timeout=DEFAULT_TIMEOUT,
            transport=transport,
            event_hooks={'response': list(response_hooks)},
        )
        self.websocket_ssl = convert_to_websocket_ssl(verify=verify)

    @property
    def base_url(self) -> httpx.URL:
        """The URL that request paths are relative to."""
        return self._http.base_url

    @base_url.setter
    def base_url(self, url: str) -> None:
        self._http.base_url = url

    def request(
        self,
        method: str,
        path: str,
        *,
        params: t.Mapping[str, t.Any] | None = None,
        json: t.Any = None,  # noqa: ANN401
    ) -> httpx.Response:
        """Send a request to the API.

        Args:
            method: HTTP method.
            path: Path of the endpoint relative to the API URL.
            params: Query parameters.
            json: Body, sent as JSON when it is not None.

        Returns:
            The response, with a 2xx status.

        Raises:
            APIStatusError: The API answered with another status.
            ValueError: No API key is configured and no access token is set,
                or the API URL is plain http to another machine and
                `QMZConfig.allow_insecure_transport` is not set.

        """
        response = self._http.request(method, path, params=params, json=json)
        return raise_for_status(response)

    def get(
        self, path: str, *, params: t.Mapping[str, t.Any] | None = None,
    ) -> httpx.Response:
        """Send a GET request to the API. `request` describes the errors."""
        return self.request('GET', path, params=params)

    def post(self, path: str, *, json: t.Any = None) -> httpx.Response:  # noqa: ANN401
        """Send a POST request to the API. `request` describes the errors."""
        return self.request('POST', path, json=json)

    def delete(self, path: str) -> httpx.Response:
        """Send a DELETE request to the API. `request` describes the errors."""
        return self.request('DELETE', path)

    @contextmanager
    def open_websocket(
        self,
        path: str,
        *,
        open_timeout: float | None = 10,
    ) -> t.Iterator[ClientConnection]:
        """Open a WebSocket connection to the API.

        The connection carries the same credential as the HTTP requests. It is
        closed when the context exits.

        Args:
            path: Path of the endpoint relative to the API URL.
            open_timeout: Seconds allowed for the opening handshake. None waits
                indefinitely.

        Yields:
            The open connection.

        Raises:
            APIStatusError: The API rejected the opening handshake.
            ValueError: No API key is configured and no access token is set,
                ``path`` leads to an origin other than that of the API URL, or the API
                URL is plain http to another machine and
                `QMZConfig.allow_insecure_transport` is not set.

        """
        merged = self._http._merge_url(path)  # noqa: SLF001
        if not self._auth.is_api_origin(merged):
            msg = (f'Refusing to open a WebSocket to '
                   f'{merged.scheme}://{merged.netloc.decode()}. '
                   f'The credential is sent to {self.base_url} only.')
            raise ValueError(msg)
        scheme = 'wss' if merged.scheme == 'https' else 'ws'
        url = merged.copy_with(scheme=scheme)
        try:
            ws = connect_with_credential(
                str(url),
                credential=self._auth.build_auth_headers(url),
                additional_headers={},
                ssl_context=self.websocket_ssl,
                open_timeout=open_timeout,
            )
        except InvalidStatus as err:
            response = _convert_handshake_response(err.response, url)
            raise build_status_error(response) from err
        with ws:
            yield ws

    def close(self) -> None:
        """Close the HTTP connection pool and its transport."""
        self._http.close()
