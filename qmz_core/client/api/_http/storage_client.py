"""HTTP requests to signed storage URLs."""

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

from qmz_core.client.api._http.status_errors import raise_for_status
from qmz_core.client.api._http.timeouts import DEFAULT_TIMEOUT

if t.TYPE_CHECKING:
    import ssl


class StorageClient:
    """HTTP connection to the storage hosts.

    The requests carry no credential, because the signature in a storage URL
    is the only authorization those hosts need.
    """

    def __init__(
        self,
        *,
        verify: ssl.SSLContext | bool,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        """Open the HTTP connection pool.

        Args:
            verify: TLS setting of the requests.
            transport: httpx transport of the requests. By default httpx opens
                its own network connections.

        """
        self._http = httpx.Client(
            verify=verify, timeout=DEFAULT_TIMEOUT, transport=transport,
        )

    @contextmanager
    def stream(self, url: str) -> t.Iterator[httpx.Response]:
        """Stream the content of a signed storage URL.

        Yields:
            The response, with a 2xx status and its body not read yet.

        Raises:
            APIStatusError: The storage host answered with another status.

        """
        with self._http.stream('GET', url) as response:
            yield raise_for_status(response)

    def put(
        self,
        url: str,
        content: bytes,
        *,
        headers: t.Mapping[str, str] | None = None,
        timeout: float | None = None,
    ) -> httpx.Response:
        """Upload ``content`` to a signed storage URL.

        Args:
            url: The signed URL.
            content: The bytes to upload.
            headers: Extra headers that the storage host requires.
            timeout: Seconds allowed for the request. Defaults to
                `DEFAULT_TIMEOUT`.

        Returns:
            The response, with a 2xx status.

        Raises:
            APIStatusError: The storage host answered with another status.

        """
        response = self._http.put(
            url,
            content=content,
            headers=headers,
            timeout=DEFAULT_TIMEOUT if timeout is None else timeout,
        )
        return raise_for_status(response)

    def close(self) -> None:
        """Close the HTTP connection pool and its transport."""
        self._http.close()
