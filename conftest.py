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

"""Shared pytest fixtures for the qmz_core test suite.

Atomic tests never leave this machine. The ``client`` fixture sends HTTP
through an in-memory ``httpx.MockTransport`` that serves ``mock_api``.
"""

from __future__ import annotations

import json
import os
import typing as t

import h5py
import httpx
import numpy as np
import pytest

from qmz_core import Qmz
from qmz_core.client._context import set_default_client

_UNSET = object()


class MockAPI:
    """In-memory route table served through ``httpx.MockTransport``.

    Routes are keyed by ``(method, path)``. Every request the client makes
    is recorded in ``requests`` so tests can assert on bodies and params. A
    request without a route gets a 404 response.
    """

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self._routes: dict[
            tuple[str, str], t.Callable[[httpx.Request], httpx.Response]
        ] = {}

    @staticmethod
    def _make_route_key(method: str, path: str) -> tuple[str, str]:
        if not path.startswith('/'):
            path = '/' + path
        return (method.upper(), path)

    def add(
        self,
        method: str,
        path: str,
        *,
        json: t.Any = _UNSET,
        content: bytes | None = None,
        text: str | None = None,
        status_code: int = 200,
    ) -> None:
        """Register a static response for ``method path``."""

        def _handler(_request: httpx.Request) -> httpx.Response:
            kwargs: dict[str, t.Any] = {}
            if json is not _UNSET:
                kwargs['json'] = json
            if content is not None:
                kwargs['content'] = content
            if text is not None:
                kwargs['text'] = text
            return httpx.Response(status_code, **kwargs)

        self._routes[self._make_route_key(method, path)] = _handler

    def add_handler(
        self,
        method: str,
        path: str,
        handler: t.Callable[[httpx.Request], httpx.Response],
    ) -> None:
        """Register a dynamic handler for ``method path``."""
        self._routes[self._make_route_key(method, path)] = handler

    def find_requests(self, method: str, path: str) -> list[httpx.Request]:
        """Return the recorded requests matching ``method path``."""
        key = self._make_route_key(method, path)
        return [
            r for r in self.requests if (r.method, r.url.path) == key
        ]

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        key = (request.method, request.url.path)
        handler = self._routes.get(key)
        if handler is None:
            return httpx.Response(
                404, json={'message': f'no mock route for {key}'},
            )
        return handler(request)


def write_result_h5(
    path,
    *,
    states,
    energies,
    metadata=None,
    labels=None,
    extra=None,
    attrs=None,
) -> None:
    """Write a solver result file with a ``Spectrum`` group.

    ``metadata`` defaults to an empty dict. ``attrs`` become attributes of
    the group and ``extra`` adds one dataset per key.
    """
    with h5py.File(path, 'w') as hdf:
        spectrum = hdf.require_group('Spectrum')
        for key, value in (attrs or {}).items():
            spectrum.attrs[key] = value
        spectrum.create_dataset('states', data=np.asarray(states, dtype=np.int8))
        spectrum.create_dataset('energies', data=np.asarray(energies))
        spectrum.create_dataset(
            'metadata', data=json.dumps({} if metadata is None else metadata),
        )
        if labels is not None:
            spectrum.create_dataset('labels', data=labels)
        for key, value in (extra or {}).items():
            spectrum.create_dataset(key, data=value)


@pytest.fixture(autouse=True)
def _no_qmz_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the API URL and token of the environment out of every test."""
    for name in list(os.environ):
        if name.startswith('QMZ'):
            monkeypatch.delenv(name)


@pytest.fixture(autouse=True)
def _no_default_client() -> t.Iterator[None]:
    """Start and end every test without a default client."""
    set_default_client(None)
    yield
    set_default_client(None)


@pytest.fixture
def mock_api() -> MockAPI:
    """An empty in-memory route table."""
    return MockAPI()


@pytest.fixture
def client(mock_api: MockAPI) -> t.Iterator[Qmz]:
    """A client of a fake host whose HTTP requests go to ``mock_api``."""
    with Qmz(
        token='test-token',
        url='https://api.test',
        transport=httpx.MockTransport(mock_api),
    ) as qmz:
        yield qmz
