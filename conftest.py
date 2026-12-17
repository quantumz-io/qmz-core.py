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
through an in-memory ``httpx.MockTransport`` that serves ``mock_api``. The
``fake_websockets`` fixture replaces WebSocket connections by ``FakeWS`` objects.
"""

from __future__ import annotations

import json
import os
import typing as t
from contextlib import contextmanager

import h5py
import httpx
import numpy as np
import pytest

from qmz_core import Job, Qmz
from qmz_core.client._context import set_default_client
from qmz_core.client.api._http import APIClient

if t.TYPE_CHECKING:
    from pathlib import Path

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


class FakeWS:
    """Stand-in for a ``websockets`` client connection.

    ``recv`` pops the next message of ``recv_messages``. Once the queue is empty
    it returns the upload acknowledgment of the last sent payload, its length as
    three little-endian bytes. It raises a message that is an exception instance
    and returns the result of a message that is a callable. A callable lets a
    test delay a message. ``send`` records every payload in ``sent``.
    ``recv_timeouts`` holds every ``timeout`` passed to ``recv``.
    """

    def __init__(self, recv_messages: t.Iterable[t.Any] = ()) -> None:
        self.sent: list[bytes] = []
        self.recv_calls = 0
        self.recv_timeouts: list[t.Optional[float]] = []
        self._messages = list(recv_messages)

    def send(self, data: bytes) -> None:
        self.sent.append(data)

    def recv(self, timeout: t.Optional[float] = None, decode: bool = True) -> t.Any:  # noqa: FBT001, FBT002
        self.recv_calls += 1
        self.recv_timeouts.append(timeout)
        if self._messages:
            message = self._messages.pop(0)
            if isinstance(message, BaseException):
                raise message
            return message() if callable(message) else message
        return len(self.sent[-1]).to_bytes(3, 'little')


def make_file_json(
    file_id: str = 'f1',
    *,
    name: str = 'data.h5',
    size: int = 10,
    uploaded_bytes: int = 0,
    problem_id: str | None = None,
    status: str = 'pending',
) -> dict:
    return {
        'id': file_id,
        'name': name,
        'size': size,
        'uploadedBytes': uploaded_bytes,
        'problemId': problem_id,
        'createdAt': '2026-01-01T00:00:00Z',
        'updatedAt': '2026-01-01T00:00:00Z',
        'status': status,
    }


def make_job_json(job_id: str = 'j1', status: str = 'running', **overrides) -> dict:
    payload = {
        'id': job_id,
        'createdAt': '2026-01-01T00:00:00Z',
        'updatedAt': '2026-01-01T00:00:00Z',
        'status': status,
    }
    payload.update(overrides)
    return payload


def make_job(status: str = 'running', **overrides) -> Job:
    return Job.model_validate(make_job_json(status=status, **overrides))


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


@pytest.fixture
def fake_websockets(
    monkeypatch: pytest.MonkeyPatch,
) -> t.Callable[..., list[str]]:
    """Return an installer of fake WebSocket connections.

    ``paths = fake_websockets(ws1, ws2, ...)`` patches ``APIClient.open_websocket``.
    Each call to ``open_websocket`` then records its path in ``paths`` and
    yields the next connection. A connection that is an exception instance is
    raised instead.
    """

    def install(*connections: t.Union[FakeWS, BaseException]) -> list[str]:
        queue = list(connections)
        opened_paths: list[str] = []

        @contextmanager
        def fake_open_websocket(_self: APIClient, path: str) -> t.Iterator[FakeWS]:
            opened_paths.append(path)
            connection = queue.pop(0)
            if isinstance(connection, BaseException):
                raise connection
            yield connection

        monkeypatch.setattr(APIClient, 'open_websocket', fake_open_websocket)
        return opened_paths

    return install


@pytest.fixture
def temp_dir(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """A temporary directory where the jobs resource caches result files."""
    monkeypatch.setattr(
        'qmz_core.client.api.resources.jobs.resource.gettempdir',
        lambda: str(tmp_path),
    )
    return tmp_path
