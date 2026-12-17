"""WebSocket connections that carry a credential."""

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

import logging
import typing as t

from websockets.sync.client import ClientConnection, connect
from websockets.uri import parse_uri

try:
    from websockets.proxy import get_proxy, parse_proxy
except ImportError:  # websockets 15 keeps them in websockets.uri
    from websockets.uri import get_proxy, parse_proxy

if t.TYPE_CHECKING:
    import ssl


class _CredentialHidingLogger(logging.LoggerAdapter):
    """Logger of a WebSocket connection that hides the credential values.

    websockets logs every header of the opening handshake at DEBUG level with
    the header value as a log argument. Each argument equal to a credential
    value is written as ``[credential]``.
    """

    def __init__(self, logger: logging.Logger, secrets: t.Iterable[str]) -> None:
        super().__init__(logger, {})
        self._secrets = frozenset(secrets)

    def log(self, level: int, msg: object, *args: object, **kwargs: t.Any) -> None:  # noqa: ANN401
        """Log the record with every credential value replaced by ``[credential]``."""
        args = tuple(
            '[credential]' if isinstance(arg, str) and arg in self._secrets else arg
            for arg in args
        )
        super().log(level, msg, *args, **kwargs)


def _uses_https_proxy(url: str) -> bool:
    """Whether websockets connects to ``url`` through an https:// proxy."""
    proxy = get_proxy(parse_uri(url))
    return proxy is not None and parse_proxy(proxy).scheme == 'https'


def connect_with_credential(
    url: str,
    *,
    credential: dict[str, str],
    additional_headers: dict[str, str] | None = None,
    ssl_context: ssl.SSLContext | None,
    open_timeout: float | None,
) -> ClientConnection:
    """Open a WebSocket connection whose handshake carries a credential.

    The handshake carries the headers of ``credential`` and of
    ``additional_headers``. The values of ``credential`` never reach the logs.
    ``ssl_context`` applies to a wss:// URL and to an https:// proxy. A ws:// URL
    has no TLS and ignores it. httpx ignores ``verify`` for http:// in the same
    way.

    Raises:
        ValueError: A header is in both ``credential`` and
            ``additional_headers``. Header names are compared without case.

    """
    additional_headers = additional_headers or {}
    if overlap := {name.lower() for name in credential} & {
        name.lower() for name in additional_headers
    }:
        msg = (
            f'Headers {sorted(overlap)} are given both as credential and as '
            'additional header.'
        )
        raise ValueError(msg)
    proxy_options = {}
    if _uses_https_proxy(url):
        proxy_options['proxy_ssl'] = ssl_context
    return connect(
        url,
        ssl=ssl_context if parse_uri(url).secure else None,
        open_timeout=open_timeout,
        additional_headers={**additional_headers, **credential},
        logger=_CredentialHidingLogger(
            logging.getLogger('websockets.client'), credential.values(),
        ),
        **proxy_options,
    )
