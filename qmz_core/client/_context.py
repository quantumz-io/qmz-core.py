"""The current client and the default client."""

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

import atexit
import threading
import typing as t
from contextlib import contextmanager
from contextvars import ContextVar

if t.TYPE_CHECKING:
    from qmz_core.client._qmz import Qmz

_context_client: ContextVar[t.Optional[Qmz]] = ContextVar(
    'qmz_client', default=None,
)
_default_client: t.Optional[Qmz] = None
_created_default_client: t.Optional[Qmz] = None
_default_client_lock = threading.Lock()


@contextmanager
def use_client(client: Qmz) -> t.Generator[Qmz, None, None]:
    """Make ``client`` the current client.

    Solvers and the class methods of the objects reach the API through the
    current client. So do objects that were not read through a client. The
    value belongs to the current thread or task. A worker thread sees it when it
    is started with the context copied. Leaving the block restores the previous
    client. Entering a `Qmz` client with ``with`` calls this function.

    Yields:
        ``client``.

    Example:
        >>> with use_client(Qmz(token=other_token)):
        ...     result = solver.sample(bqm)

    """
    reset_token = _context_client.set(client)
    try:
        yield client
    finally:
        _context_client.reset(reset_token)


def get_current_client() -> Qmz:
    """Return the current client.

    It is the client of the innermost `use_client` block, or else the default
    client. Without `set_default_client` the first call creates a `Qmz` client
    that reads the environment. The created client is closed when the
    interpreter exits.

    Raises:
        ValueError: The environment holds a damaged API key or URL.

    """
    client = _context_client.get()
    if client is not None:
        return client
    global _default_client, _created_default_client  # noqa: PLW0603
    with _default_client_lock:
        if _default_client is None:
            # Imported here because the module of the client imports this one.
            from qmz_core.client._qmz import Qmz  # noqa: PLC0415

            _default_client = _created_default_client = Qmz()
            atexit.register(_default_client.close)
        return _default_client


def set_default_client(client: Qmz | None) -> None:
    """Make ``client`` the client used outside every `use_client` block.

    The previous default client is closed when `get_current_client` created
    it. A client passed to this function stays open. With None the next
    `get_current_client` call creates a client from the environment.
    """
    global _default_client, _created_default_client  # noqa: PLW0603
    with _default_client_lock:
        if _created_default_client not in (None, client):
            _created_default_client.close()
        _created_default_client = None
        _default_client = client
